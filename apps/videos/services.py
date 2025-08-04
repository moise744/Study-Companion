# apps/videos/services.py
import os
import logging
import tempfile
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import re
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse

# Import with fallbacks for optional dependencies
try:
    import whisper
    import torch
    WHISPER_AVAILABLE = True
except ImportError:
    WHISPER_AVAILABLE = False
    whisper = None
    torch = None

try:
    import yt_dlp
    YT_DLP_AVAILABLE = True
except ImportError:
    YT_DLP_AVAILABLE = False
    yt_dlp = None

try:
    from pydub import AudioSegment
    PYDUB_AVAILABLE = True
except ImportError:
    PYDUB_AVAILABLE = False
    AudioSegment = None

logger = logging.getLogger(__name__)

class VideoProcessorService:
    def __init__(self, download_dir: str = None):
        """
        Initialize Video Processor with offline capabilities
        
        Args:
            download_dir: Directory to save downloaded videos (optional)
        """
        self.download_dir = download_dir or os.path.join(os.getcwd(), 'downloads')
        self.whisper_model = None
        self.current_model_size = 'base'
        self.available_whisper_models = ['tiny', 'base', 'small', 'medium', 'large']
        
        # Create download directory
        os.makedirs(self.download_dir, exist_ok=True)
        
        # Initialize components
        if WHISPER_AVAILABLE:
            self._init_whisper_model()
        else:
            logger.warning("Whisper not available. Install with: pip install openai-whisper")
        
        if YT_DLP_AVAILABLE:
            self._setup_yt_dlp()
        else:
            logger.error("yt-dlp not available. Install with: pip install yt-dlp")
            raise ImportError("yt-dlp is required but not installed")
        
        logger.info(f"VideoProcessorService initialized. Downloads: {self.download_dir}")
    
    def _init_whisper_model(self, model_size: str = 'base'):
        """
        Initialize Whisper model for offline transcription
        Models available: tiny, base, small, medium, large
        - tiny: 39 MB, fastest but least accurate
        - base: 74 MB, good balance (RECOMMENDED)
        - small: 244 MB, better accuracy
        - medium: 769 MB, high accuracy
        - large: 1550 MB, best accuracy but slowest
        """
        if not WHISPER_AVAILABLE:
            logger.warning("Whisper not available")
            return
        
        try:
            logger.info(f"Loading Whisper {model_size} model (this may take a while on first run)...")
            
            # Check if CUDA is available for GPU acceleration
            device = "cuda" if torch and torch.cuda.is_available() else "cpu"
            logger.info(f"Using device: {device}")
            
            self.whisper_model = whisper.load_model(model_size, device=device)
            self.current_model_size = model_size
            logger.info(f"Whisper {model_size} model loaded successfully on {device}")
            
        except Exception as e:
            logger.error(f"Failed to load Whisper model: {e}")
            self.whisper_model = None
    
    def _setup_yt_dlp(self):
        """Setup yt-dlp configuration for robust video downloading"""
        self.yt_dlp_opts = {
            'format': 'best[height<=720]/best',  # Limit to 720p to save space, fallback to best
            'outtmpl': os.path.join(self.download_dir, '%(title)s_%(id)s.%(ext)s'),
            'writesubtitles': True,  # Download subtitles if available
            'writeautomaticsub': True,  # Download auto-generated subtitles
            'subtitleslangs': ['en', 'en-US', 'en-GB', 'auto'],  # Preferred subtitle languages
            'ignoreerrors': True,  # Continue on errors
            'no_warnings': False,
            'extractaudio': False,  # Keep video by default
            'merge_output_format': 'mp4',  # Ensure mp4 output
            'postprocessors': [{
                'key': 'FFmpegVideoConvertor',
                'preferedformat': 'mp4',
            }],
            # 🔥 PLAYLIST PREVENTION - FIXED (removed max_downloads)
            'noplaylist': True,        # Don't download playlists
            'playlistend': 1,         # If playlist detected, only get first item
            'playliststart': 1,       # Start from first item
            'extract_flat': False,    # Don't extract playlist info
            # REMOVED: 'max_downloads': 1,  # This was causing the error!
        }
    
    def _is_playlist_url(self, url: str) -> bool:
        """
        🔥 Check if URL is likely a playlist before processing
        """
        playlist_indicators = [
            'list=',           # YouTube playlists
            'playlist',        # General playlist indicator
            '/playlists/',     # Playlist path
            '/sets/',          # SoundCloud sets
            '/albums/',        # Album collections
            'radio=1',         # YouTube radio
            'start_radio=1',   # YouTube auto-play
            '&list=',          # Playlist parameter
            '?list=',          # Playlist parameter
            '/playlist?',      # Playlist URL format
        ]
        
        url_lower = url.lower()
        for indicator in playlist_indicators:
            if indicator in url_lower:
                logger.warning(f"🚨 PLAYLIST DETECTED: {indicator} in URL")
                return True
        
        return False
    
    def _clean_url_for_single_video(self, url: str) -> str:
        """
        🔥 AGGRESSIVE URL cleaning to ensure single video
        """
        try:
            parsed = urlparse(url)
            
            # YouTube URL cleaning
            if 'youtube.com' in parsed.netloc or 'youtu.be' in parsed.netloc:
                
                # Handle youtu.be format
                if 'youtu.be' in parsed.netloc:
                    video_id = parsed.path.strip('/')
                    if '?' in video_id:
                        video_id = video_id.split('?')[0]
                    # Convert to clean youtube.com format
                    clean_url = f"https://www.youtube.com/watch?v={video_id}"
                    logger.info(f"🧹 Converted youtu.be: {url} -> {clean_url}")
                    return clean_url
                
                # Handle youtube.com format
                query_params = parse_qs(parsed.query)
                
                # Extract ONLY the video ID, ignore everything else
                video_id = None
                if 'v' in query_params:
                    video_id = query_params['v'][0]
                
                if video_id:
                    # Return ONLY the video URL with no other parameters
                    clean_url = f"https://www.youtube.com/watch?v={video_id}"
                    logger.info(f"🧹 Cleaned YouTube URL: {url} -> {clean_url}")
                    return clean_url
            
            # For other platforms, remove playlist parameters
            if parsed.query:
                query_params = parse_qs(parsed.query)
                
                # Remove ALL playlist-related parameters
                playlist_params = [
                    'list', 'index', 'start_radio', 'radio', 'playlist',
                    'set', 'collection', 'album', 'channel', 'user',
                    'autoplay', 'loop', 'shuffle'
                ]
                
                for param in playlist_params:
                    query_params.pop(param, None)
                
                # Keep only essential video parameters
                essential_params = ['v', 't', 'time_continue', 'start']
                filtered_params = {k: v for k, v in query_params.items() if k in essential_params}
                
                # Rebuild URL with clean query
                new_query = urlencode(filtered_params, doseq=True)
                clean_url = urlunparse((
                    parsed.scheme, parsed.netloc, parsed.path,
                    parsed.params, new_query, parsed.fragment
                ))
                
                if clean_url != url:
                    logger.info(f"🧹 Cleaned URL: {url} -> {clean_url}")
                    return clean_url
            
        except Exception as e:
            logger.warning(f"URL cleaning failed: {e}")
        
        return url
    
    def download_video(self, url: str, audio_only: bool = False, single_video: bool = True) -> Dict[str, any]:
        """
        Download video from various platforms (YouTube, TikTok, Twitter, etc.)
        
        Args:
            url: Video URL
            audio_only: If True, download only audio
            single_video: If True, enforce single video download and prevent playlists
            
        Returns:
            Dict with download info and file paths
        """
        if not YT_DLP_AVAILABLE:
            return {
                'success': False,
                'error': 'yt-dlp is not available. Please install it.',
                'video_info': None,
                'downloaded_files': []
            }
        
        try:
            logger.info(f"🎬 Starting download from: {url}")
            
            # 🔥 STEP 1: Check for playlist URLs if single_video is True
            if single_video and self._is_playlist_url(url):
                return {
                    'success': False,
                    'error': 'Playlist URLs are not supported. Please provide a direct link to a single video.',
                    'video_info': None,
                    'downloaded_files': []
                }
            
            # 🔥 STEP 2: Clean URL to remove playlist parameters
            if single_video:
                original_url = url
                url = self._clean_url_for_single_video(url)
                if url != original_url:
                    logger.info(f"🧹 URL cleaned for single video: {url}")
            
            # Configure options for this download
            opts = self.yt_dlp_opts.copy()
            
            # 🔥 STEP 3: Add extra playlist prevention options - FIXED max_downloads issue
            if single_video:
                opts.update({
                    'noplaylist': True,
                    'playlistend': 1,
                    'playliststart': 1,
                    'extract_flat': False,
                    'flat_playlist': False,
                    # REMOVED: 'max_downloads': 1,  # This was causing the error!
                    # Instead, we'll monitor downloads in the progress hook
                })
            
            if audio_only:
                opts.update({
                    'format': 'bestaudio/best',
                    'postprocessors': [{
                        'key': 'FFmpegExtractAudio',
                        'preferredcodec': 'mp3',
                        'preferredquality': '192',
                    }],
                    'outtmpl': os.path.join(self.download_dir, '%(title)s_%(id)s_audio.%(ext)s'),
                })
            
            # 🔥 STEP 4: Pre-flight check - extract info without downloading
            logger.info("🔍 Pre-flight check: extracting video info...")
            with yt_dlp.YoutubeDL({'quiet': True, 'no_warnings': True, 'noplaylist': True}) as check_ydl:
                try:
                    info = check_ydl.extract_info(url, download=False)
                except Exception as e:
                    logger.error(f"❌ Pre-flight check failed: {e}")
                    return {
                        'success': False,
                        'error': f'Cannot access video: {str(e)}',
                        'video_info': None,
                        'downloaded_files': []
                    }
            
            # 🔥 STEP 5: Check if it's still a playlist
            if single_video and 'entries' in info:
                entries_count = len(info.get('entries', []))
                if entries_count > 1:
                    logger.error(f"❌ PLAYLIST DETECTED: {entries_count} entries found!")
                    return {
                        'success': False,
                        'error': f'URL contains a playlist with {entries_count} videos. Please provide a direct single video URL.',
                        'video_info': None,
                        'downloaded_files': []
                    }
                elif entries_count == 1:
                    # Take the single entry from the playlist container
                    info = info['entries'][0]
                    logger.info("✅ Single video extracted from playlist container")
            
            # Get video details
            video_info = {
                'title': self._clean_filename(info.get('title', 'Unknown')),
                'duration': info.get('duration', 0),
                'uploader': info.get('uploader', 'Unknown'),
                'view_count': info.get('view_count', 0),
                'upload_date': info.get('upload_date', ''),
                'description': info.get('description', '')[:500],  # Limit description length
                'url': url,
                'platform': info.get('extractor', 'Unknown'),
                'id': info.get('id', 'unknown')
            }
            
            logger.info(f"✅ Single video confirmed: '{video_info['title']}' ({video_info['duration']}s)")
            
            # 🔥 STEP 6: Download with monitoring - IMPROVED
            video_download_count = 0  # Count only actual video files
            downloaded_files = []
            
            def progress_hook(d):
                nonlocal video_download_count, downloaded_files
                if d['status'] == 'finished':
                    filename = d['filename']
                    downloaded_files.append(filename)
                    
                    # Check if this is a video file (not subtitle/info)
                    if not filename.endswith(('.srt', '.vtt', '.info.json', '.description')):
                        video_download_count += 1
                        logger.info(f"📥 Video downloaded: {os.path.basename(filename)}")
                        
                        # Safety check: abort if multiple video files
                        if single_video and video_download_count > 1:
                            logger.error("🚨 MULTIPLE VIDEO FILES DETECTED!")
                            raise Exception("Multiple video downloads detected - playlist prevention failed")
                    else:
                        logger.info(f"📄 Auxiliary file downloaded: {os.path.basename(filename)}")
            
            opts['progress_hooks'] = [progress_hook]
            
            # Download the video
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([url])
            
            # Find ALL downloaded files for this video
            all_downloaded_files = self._find_downloaded_files(video_info['title'], video_info['id'])
            
            result = {
                'success': True,
                'video_info': video_info,
                'downloaded_files': all_downloaded_files,
                'has_subtitles': len([f for f in all_downloaded_files if f.endswith(('.srt', '.vtt'))]) > 0
            }
            
            logger.info(f"✅ Download completed successfully: {len(all_downloaded_files)} files ({video_download_count} video files)")
            return result
                
        except Exception as e:
            logger.error(f"❌ Download failed: {e}")
            return {
                'success': False,
                'error': str(e),
                'video_info': None,
                'downloaded_files': []
            }
    
    def _clean_filename(self, filename: str) -> str:
        """Clean filename to be filesystem-safe"""
        # Remove or replace problematic characters
        cleaned = re.sub(r'[<>:"/\\|?*]', '_', filename)
        # Limit length
        if len(cleaned) > 100:
            cleaned = cleaned[:100]
        return cleaned.strip()
    
    def _find_downloaded_files(self, title: str, video_id: str) -> List[str]:
        """Find files related to the downloaded video"""
        files = []
        
        # Search patterns
        search_patterns = [
            f"*{video_id}*",
            f"*{self._clean_filename(title)[:50]}*"
        ]
        
        for pattern in search_patterns:
            for file_path in Path(self.download_dir).glob(pattern):
                if str(file_path) not in files:
                    files.append(str(file_path))
        
        return files
    
    def transcribe_video(self, video_path: str, language: str = None) -> Dict[str, any]:
        """
        Transcribe video using offline Whisper model
        
        Args:
            video_path: Path to video file
            language: Language code (e.g., 'en', 'es', 'fr') - auto-detect if None
            
        Returns:
            Dict with transcription results
        """
        if not WHISPER_AVAILABLE or not self.whisper_model:
            return {
                'success': False,
                'error': 'Whisper model not available. Install with: pip install openai-whisper',
                'transcript': '',
                'segments': []
            }
        
        try:
            logger.info(f"Starting transcription of: {video_path}")
            
            # Extract audio from video if needed
            audio_path = self._extract_audio(video_path)
            
            # Transcribe using Whisper
            result = self.whisper_model.transcribe(
                audio_path,
                language=language,
                task='transcribe',
                verbose=False,
                word_timestamps=False  # Disable for faster processing
            )
            
            # Process segments with timestamps
            segments = []
            for segment in result.get('segments', []):
                segments.append({
                    'start': segment['start'],
                    'end': segment['end'],
                    'text': segment['text'].strip(),
                    'confidence': 1.0 - segment.get('no_speech_prob', 0)
                })
            
            # Clean up temporary audio file if created
            if audio_path != video_path and os.path.exists(audio_path):
                try:
                    os.remove(audio_path)
                except:
                    pass  # Don't fail if cleanup fails
            
            transcription_result = {
                'success': True,
                'transcript': result['text'].strip(),
                'language': result.get('language', 'unknown'),
                'segments': segments,
                'duration': segments[-1]['end'] if segments else 0
            }
            
            logger.info(f"Transcription completed: {len(segments)} segments, {transcription_result['duration']:.1f}s")
            return transcription_result
            
        except Exception as e:
            logger.error(f"Transcription failed: {e}")
            return {
                'success': False,
                'error': str(e),
                'transcript': '',
                'segments': []
            }
    
    def _extract_audio(self, video_path: str) -> str:
        """Extract audio from video file"""
        try:
            # Check if file is already audio
            if video_path.lower().endswith(('.mp3', '.wav', '.m4a', '.aac', '.ogg')):
                return video_path
            
            # Create temporary audio file
            base_name = os.path.splitext(video_path)[0]
            audio_path = f"{base_name}_temp_audio.wav"
            
            # Try pydub first
            if PYDUB_AVAILABLE:
                try:
                    video = AudioSegment.from_file(video_path)
                    # Convert to mono and lower sample rate for Whisper
                    audio = video.set_channels(1).set_frame_rate(16000)
                    audio.export(audio_path, format="wav")
                    logger.info(f"Audio extracted with pydub: {audio_path}")
                    return audio_path
                except Exception as e:
                    logger.warning(f"Pydub extraction failed: {e}")
            
            # Fallback to ffmpeg
            return self._extract_audio_ffmpeg(video_path)
            
        except Exception as e:
            logger.warning(f"Audio extraction failed: {e}")
            # Return original file and hope Whisper can handle it
            return video_path
    
    def _extract_audio_ffmpeg(self, video_path: str) -> str:
        """Extract audio using ffmpeg as fallback"""
        try:
            base_name = os.path.splitext(video_path)[0]
            audio_path = f"{base_name}_temp_audio.wav"
            
            cmd = [
                'ffmpeg', '-i', video_path,
                '-vn',  # No video
                '-acodec', 'pcm_s16le',  # Audio codec
                '-ar', '16000',  # Sample rate (Whisper prefers 16kHz)
                '-ac', '1',  # Mono
                '-y',  # Overwrite output
                audio_path
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode == 0:
                logger.info(f"Audio extracted with ffmpeg: {audio_path}")
                return audio_path
            else:
                logger.error(f"FFmpeg failed: {result.stderr}")
                return video_path
            
        except Exception as e:
            logger.error(f"FFmpeg extraction failed: {e}")
            return video_path
    
    def _extract_subtitle_text(self, subtitle_file: str) -> str:
        """Extract plain text from subtitle file"""
        try:
            with open(subtitle_file, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
            
            # Remove SRT/VTT formatting
            # Remove timestamps
            content = re.sub(r'\d{2}:\d{2}:\d{2}[.,]\d{3} --> \d{2}:\d{2}:\d{2}[.,]\d{3}', '', content)
            # Remove sequence numbers
            content = re.sub(r'^\d+$', '', content, flags=re.MULTILINE)
            # Remove VTT headers
            content = re.sub(r'^WEBVTT.*?$', '', content, flags=re.MULTILINE)
            # Remove HTML-like tags
            content = re.sub(r'<[^>]+>', '', content)
            # Remove speaker labels
            content = re.sub(r'^\w+:', '', content, flags=re.MULTILINE)
            # Clean up extra whitespace
            content = re.sub(r'\n\s*\n', '\n', content)
            content = re.sub(r'[ \t]+', ' ', content)
            
            return content.strip()
            
        except Exception as e:
            logger.error(f"Failed to extract subtitle text: {e}")
            return ""
    
    def process_video_complete(self, url: str, transcribe: bool = True, language: str = None, single_video: bool = True) -> Dict[str, any]:
        """Complete video processing: download + transcription"""
        logger.info(f"Starting complete video processing: {url}")
        
        # Step 1: Download video
        download_result = self.download_video(url, single_video=single_video)
        
        if not download_result['success']:
            return download_result
        
        # Step 2: Check for existing subtitles
        subtitle_text = ""
        if download_result['has_subtitles']:
            subtitle_files = [f for f in download_result['downloaded_files'] 
                            if f.endswith(('.srt', '.vtt'))]
            if subtitle_files:
                subtitle_text = self._extract_subtitle_text(subtitle_files[0])
        
        # Step 3: Transcribe if needed and no good subtitles found
        transcription_result = None
        if transcribe and (not subtitle_text or len(subtitle_text) < 100):
            video_files = [f for f in download_result['downloaded_files'] 
                          if not f.endswith(('.srt', '.vtt', '.info.json'))]
            
            if video_files:
                transcription_result = self.transcribe_video(video_files[0], language)
        
        # Combine results
        final_transcript = ""
        if subtitle_text:
            final_transcript = subtitle_text
            transcript_source = "subtitles"
        elif transcription_result and transcription_result['success']:
            final_transcript = transcription_result['transcript']
            transcript_source = f"whisper_{self.current_model_size}"
        else:
            transcript_source = "none"
        
        return {
            'success': True,
            'video_info': download_result['video_info'],
            'downloaded_files': download_result['downloaded_files'],
            'transcript': final_transcript,
            'transcript_source': transcript_source,
            'transcription_details': transcription_result,
            'subtitle_files': [f for f in download_result['downloaded_files'] 
                             if f.endswith(('.srt', '.vtt'))]
        }
    
    def change_whisper_model(self, model_size: str) -> bool:
        """
        Change Whisper model size
        
        Args:
            model_size: One of ['tiny', 'base', 'small', 'medium', 'large']
        """
        if not WHISPER_AVAILABLE:
            return False
        
        if model_size not in self.available_whisper_models:
            logger.error(f"Invalid model size: {model_size}")
            return False
        
        try:
            self._init_whisper_model(model_size)
            return True
        except Exception as e:
            logger.error(f"Failed to change model: {e}")
            return False
    
    def get_service_status(self) -> Dict[str, any]:
        """Get status of all service components"""
        return {
            'whisper_available': WHISPER_AVAILABLE and self.whisper_model is not None,
            'whisper_model': self.current_model_size if self.whisper_model else None,
            'yt_dlp_available': YT_DLP_AVAILABLE,
            'pydub_available': PYDUB_AVAILABLE,
            'download_directory': self.download_dir,
            'gpu_available': torch and torch.cuda.is_available() if torch else False,
            'device': "cuda" if torch and torch.cuda.is_available() else "cpu"
        }
    
    def cleanup_downloads(self, keep_recent: int = 10) -> Dict[str, int]:
        """
        Clean up old downloads, keeping only recent ones
        
        Args:
            keep_recent: Number of recent downloads to keep
            
        Returns:
            Cleanup statistics
        """
        try:
            files = list(Path(self.download_dir).glob('*'))
            files.sort(key=lambda x: x.stat().st_mtime, reverse=True)
            
            kept = 0
            removed = 0
            
            for i, file in enumerate(files):
                if i < keep_recent:
                    kept += 1
                else:
                    try:
                        file.unlink()
                        removed += 1
                    except:
                        pass  # Skip files that can't be deleted
            
            return {'kept': kept, 'removed': removed}
            
        except Exception as e:
            logger.error(f"Cleanup failed: {e}")
            return {'kept': 0, 'removed': 0}
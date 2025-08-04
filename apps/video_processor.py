import os
import logging
import tempfile
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import whisper
import yt_dlp
from pydub import AudioSegment
import torch
import re
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse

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
        self.available_whisper_models = ['tiny', 'base', 'small', 'medium', 'large']
        
        # Create download directory
        os.makedirs(self.download_dir, exist_ok=True)
        
        # Initialize components
        self._init_whisper_model()
        self._setup_yt_dlp()
        
        logger.info(f"VideoProcessorService initialized. Downloads: {self.download_dir}")
    
    def _init_whisper_model(self, model_size: str = 'base'):
        """Initialize Whisper model for offline transcription"""
        try:
            logger.info(f"Loading Whisper {model_size} model (this may take a while on first run)...")
            
            # Check if CUDA is available for GPU acceleration
            device = "cuda" if torch.cuda.is_available() else "cpu"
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
            'format': 'best[ext=mp4]/best',
            'outtmpl': os.path.join(self.download_dir, '%(title)s.%(ext)s'),
            'writesubtitles': True,
            'writeautomaticsub': True,
            'subtitleslangs': ['en', 'en-US', 'en-GB'],
            'ignoreerrors': True,
            'no_warnings': False,
            'extractaudio': False,
            'audioformat': 'mp3',
            'audioquality': '192K',
        }
    
    def _aggressive_url_cleaning(self, url: str) -> str:
        """
        🔥 NUCLEAR OPTION: Aggressively clean URL to prevent ANY playlist downloads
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
                    # Convert to youtube.com format
                    return f"https://www.youtube.com/watch?v={video_id}"
                
                # Handle youtube.com format
                query_params = parse_qs(parsed.query)
                
                # Extract ONLY the video ID
                video_id = None
                if 'v' in query_params:
                    video_id = query_params['v'][0]
                
                if video_id:
                    # Return ONLY the video URL with no other parameters
                    clean_url = f"https://www.youtube.com/watch?v={video_id}"
                    logger.info(f"🧹 Aggressively cleaned: {url} -> {clean_url}")
                    return clean_url
            
            # For other platforms, remove known playlist parameters
            if parsed.query:
                query_params = parse_qs(parsed.query)
                
                # Remove ALL playlist-related parameters
                playlist_params = [
                    'list', 'index', 'start_radio', 'radio', 'playlist',
                    'set', 'collection', 'album', 'channel', 'user'
                ]
                
                for param in playlist_params:
                    query_params.pop(param, None)
                
                # Rebuild URL with clean query
                new_query = urlencode(query_params, doseq=True)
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
    
    def _is_playlist_url(self, url: str) -> bool:
        """
        Check if URL is likely a playlist before processing
        """
        playlist_indicators = [
            'list=', 'playlist', '/playlists/', '/sets/', 
            '/albums/', 'radio=1', 'start_radio=1'
        ]
        
        url_lower = url.lower()
        for indicator in playlist_indicators:
            if indicator in url_lower:
                logger.warning(f"🚨 Detected playlist indicator: {indicator}")
                return True
        
        return False
    
    def download_video(self, url: str, audio_only: bool = False, single_video: bool = True) -> Dict[str, any]:
        """
        Download video with ABSOLUTE playlist prevention
        """
        try:
            logger.info(f"🎬 Starting download from: {url}")
            
            # 🔥 STEP 1: AGGRESSIVE URL CLEANING FIRST
            original_url = url
            url = self._aggressive_url_cleaning(url)
            
            # 🔥 STEP 2: REJECT KNOWN PLAYLIST URLS
            if self._is_playlist_url(url):
                return {
                    'success': False,
                    'error': 'URL appears to be a playlist. Please provide a direct video URL.',
                    'video_info': None,
                    'downloaded_files': []
                }
            
            # 🔥 STEP 3: NUCLEAR yt-dlp OPTIONS
            opts = {
                # File output
                'format': 'best[ext=mp4]/best' if not audio_only else 'bestaudio/best',
                'outtmpl': os.path.join(self.download_dir, '%(title)s.%(ext)s'),
                
                # Subtitle options
                'writesubtitles': True,
                'writeautomaticsub': True,
                'subtitleslangs': ['en', 'en-US', 'en-GB'],
                
                # 🔥 PLAYLIST PREVENTION - MAXIMUM SETTINGS
                'noplaylist': True,
                'playlistend': 1,
                'playliststart': 1,
                'playlist_items': '1',
                'extract_flat': False,
                'flat_playlist': False,
                'lazy_playlist': False,
                
                # Error handling
                'ignoreerrors': False,  # DON'T ignore errors
                'abort_on_error': True,  # Abort on ANY error
                'no_warnings': False,
                
                # Additional safety
                'max_downloads': 1,  # Maximum 1 download
                'break_on_existing': False,
                'break_on_reject': True,
            }
            
            # Audio-specific options
            if audio_only:
                opts['postprocessors'] = [{
                    'key': 'FFmpegExtractAudio',
                    'preferredcodec': 'mp3',
                    'preferredquality': '192',
                }]
            
            # 🔥 STEP 4: PRE-FLIGHT CHECK - Extract info WITHOUT downloading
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
            
            # 🔥 STEP 5: ABSOLUTELY REJECT PLAYLISTS
            if 'entries' in info:
                entries_count = len(info.get('entries', []))
                logger.error(f"❌ PLAYLIST DETECTED: {entries_count} entries found!")
                
                # If it's a playlist with entries, take ONLY the first one
                if entries_count > 0:
                    logger.warning(f"🚨 Taking ONLY first video from playlist of {entries_count} videos")
                    first_entry = info['entries'][0]
                    
                    # Get the direct URL of the first video
                    if 'webpage_url' in first_entry:
                        single_url = first_entry['webpage_url']
                    elif 'url' in first_entry:
                        single_url = first_entry['url']
                    else:
                        return {
                            'success': False,
                            'error': 'Could not extract single video URL from playlist',
                            'video_info': None,
                            'downloaded_files': []
                        }
                    
                    # Recursively call with the single video URL
                    logger.info(f"🔄 Retrying with single video URL: {single_url}")
                    return self.download_video(single_url, audio_only, single_video)
                else:
                    return {
                        'success': False,
                        'error': 'Empty playlist detected',
                        'video_info': None,
                        'downloaded_files': []
                    }
            
            # 🔥 STEP 6: PROCEED WITH SINGLE VIDEO DOWNLOAD
            video_info = {
                'title': info.get('title', 'Unknown'),
                'duration': info.get('duration', 0),
                'uploader': info.get('uploader', 'Unknown'),
                'view_count': info.get('view_count', 0),
                'upload_date': info.get('upload_date', ''),
                'description': info.get('description', ''),
                'url': url,
                'platform': info.get('extractor', 'Unknown')
            }
            
            logger.info(f"✅ Single video confirmed: '{video_info['title']}' ({video_info['duration']}s)")
            
            # 🔥 STEP 7: DOWNLOAD WITH MAXIMUM SAFETY
            download_count = 0
            downloaded_files = []
            
            # Hook to monitor downloads
            def progress_hook(d):
                nonlocal download_count, downloaded_files
                if d['status'] == 'finished':
                    download_count += 1
                    downloaded_files.append(d['filename'])
                    logger.info(f"📥 Downloaded: {d['filename']}")
                    
                    # 🔥 SAFETY: If somehow more than 1 file downloads, ABORT
                    if download_count > 3:  # Allow main file + subtitles
                        logger.error("🚨 TOO MANY DOWNLOADS DETECTED! ABORTING!")
                        raise Exception("Multiple downloads detected - playlist prevention failed")
            
            opts['progress_hooks'] = [progress_hook]
            
            # Perform the download
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([url])
            
            # Find ALL downloaded files for this video
            all_downloaded_files = self._find_downloaded_files(video_info['title'])
            
            result = {
                'success': True,
                'video_info': video_info,
                'downloaded_files': all_downloaded_files,
                'has_subtitles': len([f for f in all_downloaded_files if f.endswith(('.srt', '.vtt'))]) > 0
            }
            
            logger.info(f"✅ Download completed successfully: {len(all_downloaded_files)} files")
            return result
            
        except Exception as e:
            logger.error(f"❌ Download failed: {e}")
            return {
                'success': False,
                'error': str(e),
                'video_info': None,
                'downloaded_files': []
            }
    
    def _find_downloaded_files(self, title: str) -> List[str]:
        """Find files related to the downloaded video"""
        files = []
        
        # Search for files with similar names
        for file_path in Path(self.download_dir).glob('*'):
            # More flexible matching
            file_name_clean = re.sub(r'[^\w\s-]', '', file_path.stem.lower())
            title_clean = re.sub(r'[^\w\s-]', '', title.lower())
            
            # Check if title words are in filename
            title_words = title_clean.split()
            if len(title_words) > 0:
                matches = sum(1 for word in title_words if word in file_name_clean)
                if matches >= min(2, len(title_words)):  # At least 2 words match, or all if less than 2
                    files.append(str(file_path))
        
        return files
    
    # ... (rest of the methods remain the same: transcribe_video, _extract_audio, etc.)
    
    def transcribe_video(self, video_path: str, language: str = None) -> Dict[str, any]:
        """Transcribe video using offline Whisper model"""
        if not self.whisper_model:
            return {
                'success': False,
                'error': 'Whisper model not available',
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
                verbose=False
            )
            
            # Process segments with timestamps
            segments = []
            for segment in result.get('segments', []):
                segments.append({
                    'start': segment['start'],
                    'end': segment['end'],
                    'text': segment['text'].strip(),
                    'confidence': segment.get('no_speech_prob', 0)
                })
            
            # Clean up temporary audio file if created
            if audio_path != video_path and os.path.exists(audio_path):
                os.remove(audio_path)
            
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
            if video_path.lower().endswith(('.mp3', '.wav', '.m4a', '.aac')):
                return video_path
            
            # Create temporary audio file
            audio_path = video_path.rsplit('.', 1)[0] + '_temp_audio.wav'
            
            # Extract audio using pydub
            video = AudioSegment.from_file(video_path)
            video.export(audio_path, format="wav")
            
            logger.info(f"Audio extracted to: {audio_path}")
            return audio_path
            
        except Exception as e:
            logger.warning(f"Failed to extract audio with pydub: {e}")
            # Fallback: try with ffmpeg directly
            return self._extract_audio_ffmpeg(video_path)
    
    def _extract_audio_ffmpeg(self, video_path: str) -> str:
        """Extract audio using ffmpeg as fallback"""
        try:
            audio_path = video_path.rsplit('.', 1)[0] + '_temp_audio.wav'
            
            cmd = [
                'ffmpeg', '-i', video_path,
                '-vn',  # No video
                '-acodec', 'pcm_s16le',  # Audio codec
                '-ar', '16000',  # Sample rate (Whisper prefers 16kHz)
                '-ac', '1',  # Mono
                '-y',  # Overwrite output
                audio_path
            ]
            
            subprocess.run(cmd, check=True, capture_output=True)
            logger.info(f"Audio extracted with ffmpeg: {audio_path}")
            return audio_path
            
        except Exception as e:
            logger.error(f"FFmpeg extraction failed: {e}")
            # Return original file and hope Whisper can handle it
            return video_path
    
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
    
    def _extract_subtitle_text(self, subtitle_file: str) -> str:
        """Extract plain text from subtitle file"""
        try:
            import re
            
            with open(subtitle_file, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Remove SRT/VTT formatting
            content = re.sub(r'\d{2}:\d{2}:\d{2}[.,]\d{3} --> \d{2}:\d{2}:\d{2}[.,]\d{3}', '', content)
            content = re.sub(r'^\d+$', '', content, flags=re.MULTILINE)
            content = re.sub(r'^WEBVTT.*?$', '', content, flags=re.MULTILINE)
            content = re.sub(r'<[^>]+>', '', content)
            content = re.sub(r'\n\s*\n', '\n', content)
            
            return content.strip()
            
        except Exception as e:
            logger.error(f"Failed to extract subtitle text: {e}")
            return ""
    
    def change_whisper_model(self, model_size: str) -> bool:
        """Change Whisper model size"""
        if model_size not in self.available_whisper_models:
            logger.error(f"Invalid model size: {model_size}")
            return False
        
        try:
            self._init_whisper_model(model_size)
            return True
        except Exception as e:
            logger.error(f"Failed to change model: {e}")
            return False
    
    def get_supported_sites(self) -> List[str]:
        """Get list of supported video platforms"""
        try:
            with yt_dlp.YoutubeDL() as ydl:
                extractors = ydl.list_extractors()
                main_sites = []
                seen = set()
                for extractor in extractors:
                    site = extractor.split(':')[0].lower()
                    if site not in seen and len(site) > 2:
                        main_sites.append(site)
                        seen.add(site)
                
                return sorted(main_sites)[:50]
        except Exception:
            return [
                'youtube', 'tiktok', 'twitter', 'instagram', 
                'facebook', 'vimeo', 'dailymotion', 'twitch'
            ]
    
    def get_service_status(self) -> Dict[str, any]:
        """Get status of all service components"""
        return {
            'whisper_available': self.whisper_model is not None,
            'whisper_model': self.current_model_size if self.whisper_model else None,
            'download_available': True,
            'download_directory': self.download_dir,
            'supported_sites_count': len(self.get_supported_sites()),
            'gpu_available': torch.cuda.is_available(),
            'device': "cuda" if torch.cuda.is_available() else "cpu"
        }
    
    def cleanup_downloads(self, keep_recent: int = 10) -> Dict[str, int]:
        """Clean up old downloads, keeping only recent downloads"""
        try:
            files = list(Path(self.download_dir).glob('*'))
            files.sort(key=lambda x: x.stat().st_mtime, reverse=True)
            
            kept = 0
            removed = 0
            
            for i, file in enumerate(files):
                if i < keep_recent:
                    kept += 1
                else:
                    file.unlink()
                    removed += 1
            
            return {'kept': kept, 'removed': removed}
            
        except Exception as e:
            logger.error(f"Cleanup failed: {e}")
            return {'kept': 0, 'removed': 0}
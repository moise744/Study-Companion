from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib import messages
from django.views.generic import CreateView, ListView, DetailView, DeleteView
from django.urls import reverse_lazy
from django.utils import timezone
from django.conf import settings
import os
import re
import logging


try:
    from youtube_transcript_api import YouTubeTranscriptApi
    YOUTUBE_API_AVAILABLE = True
except ImportError:
    YOUTUBE_API_AVAILABLE = False
    YouTubeTranscriptApi = None

# YouTube Transcript API error classes
try:
    from youtube_transcript_api._errors import TranscriptsDisabled, NoTranscriptFound, VideoUnavailable
except ImportError:
    try:
        from youtube_transcript_api.exceptions import TranscriptsDisabled, NoTranscriptFound, VideoUnavailable
    except ImportError:
        class TranscriptsDisabled(Exception):
            pass
        class NoTranscriptFound(Exception):
            pass
        class VideoUnavailable(Exception):
            pass

from .models import VideoTranscript
from .forms import VideoTranscriptForm
from .services import VideoProcessorService  
from apps.summaries.ai_service import AIService

logger = logging.getLogger(__name__)

class VideoTranscriptCreateView(LoginRequiredMixin, CreateView):
    model = VideoTranscript
    form_class = VideoTranscriptForm
    template_name = 'videos/create_transcript.html'
    success_url = reverse_lazy('dashboard:index')
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Initialize services
        self.video_processor = VideoProcessorService(
            download_dir=getattr(settings, 'VIDEO_DOWNLOAD_DIR', 'downloads')
        )
        self.ai_service = AIService()
    
    def form_valid(self, form):
        form.instance.user = self.request.user
        
        # 🔥 STEP 1: VALIDATE URL FIRST - REJECT PLAYLIST URLS
        video_url = form.instance.video_url.strip()
        
        # Check if it's a playlist URL
        if self._is_playlist_url(video_url):
            messages.error(
                self.request, 
                'Playlist URLs are not supported. Please provide a direct link to a single video.'
            )
            return self.form_invalid(form)
        
        # Clean the URL aggressively
        cleaned_url = self._clean_video_url(video_url)
        form.instance.video_url = cleaned_url
        
        # Extract video ID from cleaned URL
        video_id = self.extract_video_id(cleaned_url)
        if not video_id:
            messages.error(self.request, 'Invalid video URL. Please provide a valid video URL from supported platforms.')
            return self.form_invalid(form)
        
        form.instance.video_id = video_id
        
        try:
            # Step 2: Try to get transcript from YouTube API first (faster)
            transcript_text = ""
            transcript_source = "none"
            
            if self._is_youtube_url(cleaned_url) and YOUTUBE_API_AVAILABLE:
                try:
                    transcript_text = self.get_youtube_transcript(video_id)
                    transcript_source = "youtube_api"
                    logger.info("Successfully got transcript from YouTube API")
                except Exception as yt_error:
                    logger.warning(f"YouTube API transcript failed: {yt_error}")
                    # Will fallback to video download + Whisper
            
            # Step 3: Download video with STRICT single video mode
            logger.info(f"🎬 Downloading video: {cleaned_url}")
            download_result = self.video_processor.download_video(
                cleaned_url, 
                audio_only=False,  # Download full video
                single_video=True  # ENFORCE single video
            )
            
            if not download_result['success']:
                error_msg = download_result.get('error', 'Unknown error')
                logger.error(f"Download failed: {error_msg}")
                messages.error(self.request, f'Failed to download video: {error_msg}')
                return self.form_invalid(form)
            
            # Update video info from download
            video_info = download_result['video_info']
            if not form.instance.title or form.instance.title.strip() == "":
                form.instance.title = video_info['title']
            
            # Store download information
            form.instance.downloaded_files = download_result['downloaded_files']
            form.instance.video_platform = video_info['platform']
            form.instance.video_duration = video_info['duration']
            
            logger.info(f"✅ Download successful: {len(download_result['downloaded_files'])} files")
            
            # Step 4: If no transcript from YouTube API, use Whisper on downloaded video
            if not transcript_text or len(transcript_text.strip()) < 50:
                logger.info("🎙️ Using Whisper for transcription...")
                
                # Find video file from downloads
                video_files = [f for f in download_result['downloaded_files'] 
                              if not f.endswith(('.srt', '.vtt', '.info.json'))]
                
                if video_files:
                    # Use Whisper to transcribe
                    transcription_result = self.video_processor.transcribe_video(
                        video_files[0], 
                        language=None  # Auto-detect
                    )
                    
                    if transcription_result['success']:
                        transcript_text = transcription_result['transcript']
                        transcript_source = f"whisper_{getattr(self.video_processor, 'current_model_size', 'base')}"
                        logger.info("✅ Successfully transcribed with Whisper")
                    else:
                        logger.error(f"Whisper transcription failed: {transcription_result.get('error')}")
                        # Try extracting from subtitle files if available
                        subtitle_files = [f for f in download_result['downloaded_files'] 
                                        if f.endswith(('.srt', '.vtt'))]
                        if subtitle_files:
                            transcript_text = self.video_processor._extract_subtitle_text(subtitle_files[0])
                            transcript_source = "downloaded_subtitles"
            
            # Ensure we have some transcript
            if not transcript_text or len(transcript_text.strip()) < 10:
                messages.warning(
                    self.request, 
                    'Video downloaded successfully, but no transcript could be generated. '
                    'The video may not have audio or speech content.'
                )
                transcript_text = f"Video: {video_info['title']} - No transcript available"
            
            form.instance.transcript_text = transcript_text
            form.instance.transcript_source = transcript_source
            
            # Step 5: Generate AI summary
            if len(transcript_text.strip()) > 20:
                try:
                    summary = self.ai_service.generate_summary(transcript_text)
                    form.instance.summary = summary
                    logger.info("✅ AI summary generated successfully")
                except Exception as e:
                    logger.error(f"AI summary generation failed: {e}")
                    form.instance.summary = "Summary generation failed. Please try again later."
            else:
                form.instance.summary = "Insufficient content for summary generation."
            
        except Exception as e:
            logger.error(f"Error processing video: {e}")
            messages.error(self.request, f'Error processing video: {str(e)}')
            return self.form_invalid(form)
        
        # Save the instance
        response = super().form_valid(form)
        
        # Update usage tracking (optional)
        self._update_usage_stats()
        
        # Success message with details
        messages.success(
            self.request, 
            f'✅ Single video processed successfully! '
            f'Transcript source: {transcript_source}. '
            f'Downloaded files: {len(download_result["downloaded_files"])}'
        )
        
        return response
    
    def _is_playlist_url(self, url: str) -> bool:
        """
        🔥 STRICT playlist detection - reject any playlist URLs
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
            '/watch?list=',    # YouTube watch with list
        ]
        
        url_lower = url.lower()
        for indicator in playlist_indicators:
            if indicator in url_lower:
                logger.warning(f"🚨 PLAYLIST DETECTED: {indicator} in URL")
                return True
        
        return False
    
    def _clean_video_url(self, url: str) -> str:
        """
        🔥 AGGRESSIVE URL cleaning to ensure single video
        """
        try:
            from urllib.parse import urlparse, parse_qs, urlencode, urlunparse
            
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
                    logger.info(f"🧹 Converted youtu.be to clean format: {clean_url}")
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
    
    def _is_youtube_url(self, url):
        """Check if URL is from YouTube"""
        youtube_patterns = [
            r'youtube\.com',
            r'youtu\.be',
            r'youtube-nocookie\.com'
        ]
        return any(re.search(pattern, url, re.IGNORECASE) for pattern in youtube_patterns)
    
    def extract_video_id(self, url):
        """Extract video ID from various video platform URL formats"""
        # YouTube patterns
        youtube_patterns = [
            r'(?:youtube\.com\/watch\?v=|youtu\.be\/)([^&\n?#]+)',
            r'youtube\.com\/embed\/([^&\n?#]+)',
            r'youtube\.com\/v\/([^&\n?#]+)',
            r'youtube\.com\/shorts\/([^&\n?#]+)'
        ]
        
        for pattern in youtube_patterns:
            match = re.search(pattern, url)
            if match:
                return match.group(1)
        
        # For non-YouTube platforms, try to extract a reasonable identifier
        try:
            from urllib.parse import urlparse
            parsed = urlparse(url)
            # Use the last part of the path as ID
            path_parts = parsed.path.strip('/').split('/')
            if path_parts:
                return path_parts[-1]
        except:
            pass
        
        # Fallback: use a hash of the URL
        import hashlib
        return hashlib.md5(url.encode()).hexdigest()[:10]
    
    def get_youtube_transcript(self, video_id):
        """Get transcript from YouTube video using the API"""
        if not YOUTUBE_API_AVAILABLE or YouTubeTranscriptApi is None:
            raise Exception('YouTube Transcript API is not available')
        
        try:
            ytt_api = YouTubeTranscriptApi()
            
            # Check available transcripts
            transcript_list = ytt_api.list(video_id)
            if not transcript_list:
                raise Exception('No transcripts available for this video')
            
            # Try to fetch in preferred language order
            languages_to_try = ['en', 'en-US', 'en-GB']
            
            fetched_transcript = None
            for lang in languages_to_try:
                try:
                    fetched_transcript = ytt_api.fetch(video_id, languages=[lang])
                    break
                except:
                    continue
            
            # If English didn't work, try any available language
            if not fetched_transcript:
                fetched_transcript = ytt_api.fetch(video_id)
            
            # Extract text from transcript data
            transcript_data = fetched_transcript.to_raw_data()
            transcript_text = []
            
            for item in transcript_data:
                if isinstance(item, dict) and 'text' in item:
                    text = item['text'].strip()
                    if text:
                        transcript_text.append(text)
            
            transcript = ' '.join(transcript_text)
            
            if not transcript.strip():
                raise Exception('Transcript is empty')
                
            return transcript
            
        except TranscriptsDisabled:
            raise Exception('Transcripts are disabled for this video')
        except NoTranscriptFound:
            raise Exception('No transcript found for this video')
        except VideoUnavailable:
            raise Exception('Video is unavailable or private')
        except Exception as e:
            raise Exception(f'Failed to retrieve YouTube transcript: {str(e)}')
    
    def _update_usage_stats(self):
        """Update user usage statistics"""
        try:
            usage = getattr(self.request.user, 'usage', None)
            if not usage:
                from apps.users.models import UserUsage
                usage = UserUsage.objects.create(user=self.request.user)
            
            usage.videos_processed += 1
            usage.last_video_date = timezone.now()
            usage.save()
        except Exception as e:
            logger.warning(f"Usage tracking failed: {e}")

class VideoTranscriptListView(LoginRequiredMixin, ListView):
    model = VideoTranscript
    template_name = 'videos/transcript_list.html'
    context_object_name = 'transcripts'
    paginate_by = 10
    
    def get_queryset(self):
        return VideoTranscript.objects.filter(user=self.request.user).order_by('-created_at')

class VideoTranscriptDetailView(LoginRequiredMixin, DetailView):
    model = VideoTranscript
    template_name = 'videos/transcript_detail.html'
    context_object_name = 'transcript'
    
    def get_queryset(self):
        return VideoTranscript.objects.filter(user=self.request.user)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Add download files info if available
        transcript = self.get_object()
        if hasattr(transcript, 'downloaded_files') and transcript.downloaded_files:
            context['downloaded_files'] = transcript.downloaded_files
            context['has_downloads'] = True
        else:
            context['has_downloads'] = False
        
        return context

class VideoTranscriptDeleteView(LoginRequiredMixin, DeleteView):
    model = VideoTranscript
    template_name = 'videos/transcript_confirm_delete.html'
    success_url = reverse_lazy('dashboard:index')
    
    def get_queryset(self):
        return VideoTranscript.objects.filter(user=self.request.user)
    
    def delete(self, request, *args, **kwargs):
        # Clean up downloaded files
        transcript = self.get_object()
        if hasattr(transcript, 'downloaded_files') and transcript.downloaded_files:
            try:
                for file_path in transcript.downloaded_files:
                    if os.path.exists(file_path):
                        os.remove(file_path)
                        logger.info(f"🗑️ Cleaned up file: {file_path}")
                logger.info(f"✅ Cleaned up downloaded files for transcript {transcript.id}")
            except Exception as e:
                logger.warning(f"Failed to clean up files: {e}")
        
        messages.success(request, '✅ Video transcript deleted successfully!')
        return super().delete(request, *args, **kwargs)
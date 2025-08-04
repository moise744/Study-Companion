# apps/videos/models.py
from django.db import models
from django.contrib.auth import get_user_model
import json

User = get_user_model()

class VideoTranscript(models.Model):
    # Basic fields
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='video_transcripts')
    title = models.CharField(max_length=200)
    video_url = models.URLField()
    video_id = models.CharField(max_length=50)
    
    # Content fields
    transcript_text = models.TextField()
    summary = models.TextField(blank=True)
    word_count = models.IntegerField(default=0)
    
    # New fields for enhanced functionality
    transcript_source = models.CharField(
        max_length=50, 
        default='unknown',
        help_text='Source of transcript: youtube_api, whisper_base, downloaded_subtitles, etc.'
    )
    video_platform = models.CharField(max_length=50, default='unknown')
    video_duration = models.IntegerField(default=0, help_text='Duration in seconds')
    
    # Store downloaded file paths as JSON
    downloaded_files_json = models.TextField(
        blank=True, 
        default='[]',
        help_text='JSON array of downloaded file paths'
    )
    
    # Processing status
    processing_status = models.CharField(
        max_length=20,
        choices=[
            ('pending', 'Pending'),
            ('processing', 'Processing'),
            ('completed', 'Completed'),
            ('failed', 'Failed'),
        ],
        default='pending'
    )
    
    # Error information
    error_message = models.TextField(blank=True)
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', '-created_at']),
            models.Index(fields=['processing_status']),
        ]
    
    def __str__(self):
        return self.title
    
    @property
    def downloaded_files(self):
        """Get downloaded files as a Python list"""
        try:
            return json.loads(self.downloaded_files_json)
        except (json.JSONDecodeError, TypeError):
            return []
    
    @downloaded_files.setter
    def downloaded_files(self, value):
        """Set downloaded files from a Python list"""
        if isinstance(value, list):
            self.downloaded_files_json = json.dumps(value)
        else:
            self.downloaded_files_json = '[]'
    
    @property
    def has_video_files(self):
        """Check if any downloaded files are video files"""
        video_extensions = ['.mp4', '.avi', '.mkv', '.mov', '.webm', '.flv']
        return any(
            any(file_path.lower().endswith(ext) for ext in video_extensions)
            for file_path in self.downloaded_files
        )
    
    @property
    def has_audio_files(self):
        """Check if any downloaded files are audio files"""
        audio_extensions = ['.mp3', '.wav', '.m4a', '.aac', '.ogg']
        return any(
            any(file_path.lower().endswith(ext) for ext in audio_extensions)
            for file_path in self.downloaded_files
        )
    
    @property
    def has_subtitle_files(self):
        """Check if any downloaded files are subtitle files"""
        subtitle_extensions = ['.srt', '.vtt', '.ass', '.ssa']
        return any(
            any(file_path.lower().endswith(ext) for ext in subtitle_extensions)
            for file_path in self.downloaded_files
        )
    
    @property
    def formatted_duration(self):
        """Get duration in HH:MM:SS format"""
        if self.video_duration <= 0:
            return "Unknown"
        
        hours = self.video_duration // 3600
        minutes = (self.video_duration % 3600) // 60
        seconds = self.video_duration % 60
        
        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        else:
            return f"{minutes:02d}:{seconds:02d}"
    
    @property
    def transcript_source_display(self):
        """Get human-readable transcript source"""
        source_map = {
            'youtube_api': 'YouTube API',
            'whisper_tiny': 'Whisper (Tiny)',
            'whisper_base': 'Whisper (Base)',
            'whisper_small': 'Whisper (Small)',
            'whisper_medium': 'Whisper (Medium)',
            'whisper_large': 'Whisper (Large)',
            'downloaded_subtitles': 'Downloaded Subtitles',
            'unknown': 'Unknown'
        }
        return source_map.get(self.transcript_source, self.transcript_source.title())
    
    def save(self, *args, **kwargs):
        # Update word count
        self.word_count = len(self.transcript_text.split()) if self.transcript_text else 0
        
        # Set processing status based on content
        if not kwargs.get('skip_status_update', False):
            if self.transcript_text and self.summary:
                self.processing_status = 'completed'
            elif self.error_message:
                self.processing_status = 'failed'
            else:
                self.processing_status = 'processing'
        
        super().save(*args, **kwargs)
    
    def get_download_summary(self):
        """Get a summary of downloaded files"""
        files = self.downloaded_files
        if not files:
            return "No files downloaded"
        
        summary = {
            'total': len(files),
            'video': len([f for f in files if any(f.lower().endswith(ext) for ext in ['.mp4', '.avi', '.mkv', '.mov', '.webm'])]),
            'audio': len([f for f in files if any(f.lower().endswith(ext) for ext in ['.mp3', '.wav', '.m4a', '.aac'])]),
            'subtitles': len([f for f in files if any(f.lower().endswith(ext) for ext in ['.srt', '.vtt', '.ass'])]),
            'other': 0
        }
        summary['other'] = summary['total'] - summary['video'] - summary['audio'] - summary['subtitles']
        
        return summary
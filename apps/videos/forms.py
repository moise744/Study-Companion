# apps/videos/forms.py
from django import forms
from .models import VideoTranscript

class VideoTranscriptForm(forms.ModelForm):
    # Add choices for download options
    download_format = forms.ChoiceField(
        choices=[
            ('video', 'Video (MP4)'),
            ('audio', 'Audio Only (MP3)'),
            ('both', 'Both Video and Audio'),
        ],
        initial='video',
        widget=forms.RadioSelect(attrs={'class': 'form-radio'}),
        help_text='Choose what to download from the video'
    )
    
    # Add transcript method preference
    transcript_method = forms.ChoiceField(
        choices=[
            ('auto', 'Automatic (Try YouTube API first, then Whisper)'),
            ('youtube_only', 'YouTube API Only'),
            ('whisper_only', 'Whisper AI Only'),
        ],
        initial='auto',
        widget=forms.RadioSelect(attrs={'class': 'form-radio'}),
        help_text='Choose how to generate the transcript'
    )
    
    # Add Whisper model selection
    whisper_model = forms.ChoiceField(
        choices=[
            ('tiny', 'Tiny (Fastest, less accurate)'),
            ('base', 'Base (Balanced - Recommended)'),
            ('small', 'Small (Better accuracy)'),
            ('medium', 'Medium (High accuracy)'),
            ('large', 'Large (Best accuracy, slowest)'),
        ],
        initial='base',
        widget=forms.Select(attrs={'class': 'form-select'}),
        help_text='Whisper model size (only used if Whisper transcription is needed)'
    )
    
    class Meta:
        model = VideoTranscript
        fields = ['title', 'video_url']
        widgets = {
            'title': forms.TextInput(attrs={
                'class': 'w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500',
                'placeholder': 'Enter a title for this video (optional - will auto-generate if empty)'
            }),
            'video_url': forms.URLInput(attrs={
                'class': 'w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500',
                'placeholder': 'https://www.youtube.com/watch?v=... or other video platform URL'
            }),
        }
        help_texts = {
            'title': 'Optional - will be auto-generated from video title if left empty',
            'video_url': 'Supports YouTube, TikTok, Twitter, Vimeo, and many other platforms'
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        # Make title optional in the form
        self.fields['title'].required = False
        
        # Add custom styling classes
        for field_name, field in self.fields.items():
            if field_name not in ['download_format', 'transcript_method']:
                field.widget.attrs.update({
                    'class': field.widget.attrs.get('class', '') + ' form-input'
                })
    
    def clean_video_url(self):
        """Validate and clean the video URL"""
        url = self.cleaned_data.get('video_url')
        if not url:
            raise forms.ValidationError('Video URL is required.')
        
        # Basic URL validation
        url = url.strip()
        if not url.startswith(('http://', 'https://')):
            # Try to fix common mistakes
            if url.startswith('www.'):
                url = 'https://' + url
            elif 'youtube.com' in url or 'youtu.be' in url:
                url = 'https://' + url
            else:
                raise forms.ValidationError('Please enter a valid URL starting with http:// or https://')
        
        # Check for supported platforms (basic check)
        supported_domains = [
            'youtube.com', 'youtu.be', 'youtube-nocookie.com',
            'tiktok.com', 'twitter.com', 'x.com', 'instagram.com',
            'facebook.com', 'vimeo.com', 'dailymotion.com',
            'twitch.tv', 'reddit.com', 'streamable.com'
        ]
        
        # Extract domain for checking
        import re
        domain_match = re.search(r'https?://(?:www\.)?([^/]+)', url)
        if domain_match:
            domain = domain_match.group(1).lower()
            # Check if any supported domain is in the URL domain
            is_supported = any(supported in domain for supported in supported_domains)
            if not is_supported:
                # Don't block - yt-dlp supports many sites
                pass
        
        return url
    
    def clean(self):
        """Additional form validation"""
        cleaned_data = super().clean()
        transcript_method = cleaned_data.get('transcript_method')
        download_format = cleaned_data.get('download_format')
        
        # If user chooses youtube_only but URL is not YouTube, warn them
        video_url = cleaned_data.get('video_url', '')
        if transcript_method == 'youtube_only':
            youtube_domains = ['youtube.com', 'youtu.be', 'youtube-nocookie.com']
            if not any(domain in video_url.lower() for domain in youtube_domains):
                self.add_error('transcript_method', 
                    'YouTube API method can only be used with YouTube URLs. '
                    'Please select "Automatic" or "Whisper AI Only" for other platforms.')
        
        return cleaned_data


class VideoTranscriptEditForm(forms.ModelForm):
    """Form for editing existing transcripts"""
    
    class Meta:
        model = VideoTranscript
        fields = ['title', 'transcript_text', 'summary']
        widgets = {
            'title': forms.TextInput(attrs={
                'class': 'w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500'
            }),
            'transcript_text': forms.Textarea(attrs={
                'class': 'w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500',
                'rows': 15,
                'placeholder': 'Edit the transcript text...'
            }),
            'summary': forms.Textarea(attrs={
                'class': 'w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500',
                'rows': 5,
                'placeholder': 'Edit the summary...'
            }),
        }


class BulkDownloadForm(forms.Form):
    """Form for bulk operations on transcripts"""
    
    action = forms.ChoiceField(
        choices=[
            ('download_transcripts', 'Download Transcripts as Text Files'),
            ('download_videos', 'Re-download Videos'),
            ('regenerate_summaries', 'Regenerate Summaries'),
            ('delete_files', 'Delete Downloaded Files'),
        ],
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    
    transcript_ids = forms.CharField(
        widget=forms.HiddenInput(),
        help_text='Comma-separated list of transcript IDs'
    )
    
    def clean_transcript_ids(self):
        """Validate transcript IDs"""
        ids_str = self.cleaned_data.get('transcript_ids', '')
        if not ids_str:
            raise forms.ValidationError('No transcripts selected.')
        
        try:
            ids = [int(id_str.strip()) for id_str in ids_str.split(',') if id_str.strip()]
            if not ids:
                raise forms.ValidationError('No valid transcript IDs provided.')
            return ids
        except ValueError:
            raise forms.ValidationError('Invalid transcript IDs format.')


class VideoProcessorSettingsForm(forms.Form):
    """Form for configuring video processor settings"""
    
    default_whisper_model = forms.ChoiceField(
        choices=[
            ('tiny', 'Tiny (39MB - Fastest)'),
            ('base', 'Base (74MB - Recommended)'),
            ('small', 'Small (244MB - Better accuracy)'),
            ('medium', 'Medium (769MB - High accuracy)'),
            ('large', 'Large (1550MB - Best accuracy)'),
        ],
        initial='base',
        help_text='Default Whisper model for transcription'
    )
    
    default_download_format = forms.ChoiceField(
        choices=[
            ('best[height<=720]', '720p Maximum'),
            ('best[height<=480]', '480p Maximum'),
            ('best[height<=1080]', '1080p Maximum'),
            ('best', 'Best Available Quality'),
        ],
        initial='best[height<=720]',
        help_text='Default video quality for downloads'
    )
    
    auto_cleanup = forms.BooleanField(
        required=False,
        initial=True,
        help_text='Automatically clean up old downloads'
    )
    
    keep_recent_downloads = forms.IntegerField(
        initial=20,
        min_value=1,
        max_value=100,
        help_text='Number of recent downloads to keep when cleaning up'
    )
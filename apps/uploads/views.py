from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib import messages
from django.views.generic import CreateView, ListView, DetailView, DeleteView
from django.urls import reverse_lazy
from django.conf import settings
import PyPDF2
import io

from .models import Note
from .forms import NoteForm, FileUploadForm
from apps.users.models import UserUsage

class NoteCreateView(LoginRequiredMixin, CreateView):
    model = Note
    form_class = NoteForm
    template_name = 'uploads/create_note.html'
    success_url = reverse_lazy('dashboard:index')
    
    def form_valid(self, form):
        form.instance.user = self.request.user
        response = super().form_valid(form)
        
        # Update user usage
        if form.instance.content:
            usage, created = UserUsage.objects.get_or_create(user=self.request.user)
            usage.words_processed += len(form.instance.content.split())
            usage.save()
        
        messages.success(self.request, 'Note created successfully!')
        return response

class FileUploadView(LoginRequiredMixin, CreateView):
    model = Note
    form_class = FileUploadForm
    template_name = 'uploads/upload_file.html'
    success_url = reverse_lazy('dashboard:index')
    
    def form_valid(self, form):
        form.instance.user = self.request.user
        
        # Process uploaded file
        if form.instance.file:
            try:
                content = self.extract_text_from_file(form.instance.file)
                form.instance.content = content
            except Exception as e:
                messages.error(self.request, f'Error processing file: {str(e)}')
                return self.form_invalid(form)
        
        response = super().form_valid(form)
        
        # Update user usage
        if form.instance.content:
            usage, created = UserUsage.objects.get_or_create(user=self.request.user)
            usage.words_processed += len(form.instance.content.split())
            usage.save()
            
        messages.success(self.request, 'File uploaded and processed successfully!')
        return response
    
    def extract_text_from_file(self, file):
        if file.name.endswith('.pdf'):
            return self.extract_pdf_text(file)
        elif file.name.endswith('.txt'):
            return file.read().decode('utf-8')
        else:
            raise ValueError('Unsupported file type')
    
    def extract_pdf_text(self, file):
        reader = PyPDF2.PdfReader(io.BytesIO(file.read()))
        text = ''
        for page in reader.pages:
            text += page.extract_text()
        return text

class NoteListView(LoginRequiredMixin, ListView):
    model = Note
    template_name = 'uploads/note_list.html'
    context_object_name = 'notes'
    paginate_by = 10
    
    def get_queryset(self):
        return Note.objects.filter(user=self.request.user)

class NoteDetailView(LoginRequiredMixin, DetailView):
    model = Note
    template_name = 'uploads/note_detail.html'
    context_object_name = 'note'
    
    def get_queryset(self):
        return Note.objects.filter(user=self.request.user)

class NoteDeleteView(LoginRequiredMixin, DeleteView):
    model = Note
    template_name = 'uploads/note_confirm_delete.html'
    success_url = reverse_lazy('dashboard:index')
    
    def get_queryset(self):
        return Note.objects.filter(user=self.request.user)
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.views.generic import ListView, DetailView, DeleteView
from django.urls import reverse_lazy
from django.contrib.contenttypes.models import ContentType
from django.http import JsonResponse
from .models import FlashcardSet, Flashcard
from apps.summaries.ai_service import AIService
from apps.uploads.models import Note
from apps.videos.models import VideoTranscript
import json
import logging

#  logging
logger = logging.getLogger(__name__)

@login_required
def generate_flashcards(request, content_type, object_id):
    try:
        # Get the content object
        if content_type == 'note':
            content_obj = get_object_or_404(Note, id=object_id, user=request.user)
            source_text = content_obj.content
            ct = ContentType.objects.get_for_model(Note)
        elif content_type == 'video':
            content_obj = get_object_or_404(VideoTranscript, id=object_id, user=request.user)
            source_text = content_obj.transcript_text
            ct = ContentType.objects.get_for_model(VideoTranscript)
        else:
            messages.error(request, 'Invalid content type')
            return redirect('dashboard:index')
        
        # Debug: Check if we have content
        if not source_text or len(source_text.strip()) < 50:
            messages.error(request, 'Content is too short to generate meaningful flashcards')
            return redirect('dashboard:index')
        
        logger.info(f"Generating flashcards for {content_type} {object_id}, content length: {len(source_text)}")
        
        # Check if flashcards already exist
        existing_set = FlashcardSet.objects.filter(
            user=request.user,
            content_type=ct,
            object_id=object_id
        ).first()
        
        if existing_set:
            messages.info(request, 'Flashcards already exist for this content')
            return redirect('flashcards:detail', pk=existing_set.pk)
        
        # Generate flashcards with error handling
        ai_service = AIService()
        
        try:
           
            flashcard_data = ai_service.generate_flashcards(source_text, num_cards=10)
            logger.info(f"AI service returned: {flashcard_data}")
        except Exception as e:
            logger.error(f"AI service error: {str(e)}")
            messages.error(request, f'AI service error: {str(e)}')
            return redirect('dashboard:index')
        
        if not flashcard_data:
            logger.warning("AI service returned empty or None flashcard data")
            messages.error(request, 'Could not generate flashcards from this content. The AI service may be unavailable.')
            return redirect('dashboard:index')
        
        # Validate flashcard data structure
        if not isinstance(flashcard_data, list):
            logger.error(f"Invalid flashcard data type: {type(flashcard_data)}")
            messages.error(request, 'Invalid response from AI service')
            return redirect('dashboard:index')
        
        # Create flashcard set
        flashcard_set = FlashcardSet.objects.create(
            user=request.user,
            title=f"Flashcards: {content_obj.title}",
            content_type=ct,
            object_id=object_id
        )
        
        # Create individual flashcards with validation
        created_count = 0
        for i, card_data in enumerate(flashcard_data):
            try:
                if not isinstance(card_data, dict):
                    logger.warning(f"Invalid card data at index {i}: {card_data}")
                    continue
                
                question = card_data.get('question', '').strip()
                answer = card_data.get('answer', '').strip()
                
                if not question or not answer:
                    logger.warning(f"Empty question or answer at index {i}: {card_data}")
                    continue
                
                Flashcard.objects.create(
                    flashcard_set=flashcard_set,
                    question=question,
                    answer=answer,
                    difficulty='medium'  
                )
                created_count += 1
                
            except Exception as e:
                logger.error(f"Error creating flashcard {i}: {str(e)}")
                continue
        
        if created_count == 0:
            # Clean up empty flashcard set
            flashcard_set.delete()
            messages.error(request, 'No valid flashcards could be created from the AI response')
            return redirect('dashboard:index')
        
        messages.success(request, f'Generated {created_count} flashcards successfully!')
        return redirect('flashcards:detail', pk=flashcard_set.pk)
        
    except Exception as e:
        logger.error(f"Unexpected error in generate_flashcards: {str(e)}")
        messages.error(request, 'An unexpected error occurred. Please try again.')
        return redirect('dashboard:index')


class FlashcardSetListView(LoginRequiredMixin, ListView):
    model = FlashcardSet
    template_name = 'flashcards/set_list.html'
    context_object_name = 'flashcard_sets'
    paginate_by = 10
    
    def get_queryset(self):
        return FlashcardSet.objects.filter(user=self.request.user)

class FlashcardSetDetailView(LoginRequiredMixin, DetailView):
    model = FlashcardSet
    template_name = 'flashcards/set_detail.html'
    context_object_name = 'flashcard_set'
    
    def get_queryset(self):
        print(FlashcardSet.objects.filter(user=self.request.user))
        return FlashcardSet.objects.filter(user=self.request.user)

@login_required
def study_flashcards(request, pk):
    flashcard_set = get_object_or_404(FlashcardSet, pk=pk, user=request.user)
    
   
    cards = list(flashcard_set.cards.values(
        'id', 
        'question', 
        'answer',
        'difficulty'
    ))
    
    context = {
        'flashcard_set': flashcard_set,
        'cards_json': json.dumps(cards),
        'cards': cards,
        'total_cards': len(cards)
    }
    
    return render(request, 'flashcards/study.html', context)

@login_required
def update_difficulty(request, pk):
    if request.method == 'POST' and request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        flashcard = get_object_or_404(Flashcard, pk=pk, flashcard_set__user=request.user)
        difficulty = request.POST.get('difficulty')
        
        if difficulty in dict(Flashcard.DIFFICULTY_CHOICES).keys():
            flashcard.difficulty = difficulty
            flashcard.save()
            return JsonResponse({'status': 'success'})
    
    return JsonResponse({'status': 'error'}, status=400)

class FlashcardSetDeleteView(LoginRequiredMixin, DeleteView):
    model = FlashcardSet
    template_name = 'flashcards/set_confirm_delete.html'
    success_url = reverse_lazy('dashboard:index')
    
    def get_queryset(self):
        return FlashcardSet.objects.filter(user=self.request.user)
    



@login_required
def debug_flashcards(request):
    """Debug endpoint to test flashcard generation"""
    if request.method == 'POST':
        text = request.POST.get('text', '')
        num_cards = int(request.POST.get('num_cards', 5))
        
       
        from apps.summaries.ai_service import AIService
        
        ai_service = AIService()
        
        # Check service status
        status = ai_service.get_service_status()
        print(f"AI Service Status: {status}")
        
        # Test flashcard generation with detailed logging
        try:
            print(f"Input text length: {len(text)}")
            print(f"Input text preview: {text[:200]}...")
            
            flashcards = ai_service.generate_flashcards(text, num_cards)
            
            print(f"Generated {len(flashcards)} flashcards")
            for i, card in enumerate(flashcards):
                print(f"Card {i+1}: Q: {card.get('question', 'NO QUESTION')}")
                print(f"Card {i+1}: A: {card.get('answer', 'NO ANSWER')}")
            
            return JsonResponse({
                'success': True,
                'flashcards': flashcards,
                'count': len(flashcards),
                'status': status
            })
            
        except Exception as e:
            import traceback
            error_details = traceback.format_exc()
            print(f"Error generating flashcards: {error_details}")
            
            return JsonResponse({
                'success': False,
                'error': str(e),
                'traceback': error_details,
                'status': status
            })
    
    return render(request, 'debug_flashcards.html')



@login_required
def generate_flashcards_view(request):
    """Your existing flashcard generation view with better error handling"""
    if request.method == 'POST':
        text = request.POST.get('text', '').strip()
        num_cards = int(request.POST.get('num_cards', 10))
        
        # Add validation
        if not text:
            return JsonResponse({
                'success': False,
                'error': 'No text provided'
            })
        
        if len(text) < 50:
            return JsonResponse({
                'success': False,
                'error': 'Text too short (minimum 50 characters)'
            })
        
        try:
            from summaries.ai_service import AIService
            ai_service = AIService()
            
            # Log the attempt
            logger.info(f"User {request.user.id} generating flashcards from {len(text)} characters")
            
            flashcards = ai_service.generate_flashcards(text, num_cards)
            
            if not flashcards:
                logger.warning(f"No flashcards generated for user {request.user.id}")
                return JsonResponse({
                    'success': False,
                    'error': 'Unable to generate flashcards from this text. Please try different content.'
                })
            
            logger.info(f"Successfully generated {len(flashcards)} flashcards for user {request.user.id}")
            
            return JsonResponse({
                'success': True,
                'flashcards': flashcards
            })
            
        except Exception as e:
            logger.error(f"Flashcard generation failed for user {request.user.id}: {str(e)}", exc_info=True)
            return JsonResponse({
                'success': False,
                'error': 'Failed to generate flashcards. Please try again or contact support.'
            })
    
    return render(request, 'flashcards.html')
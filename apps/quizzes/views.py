
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.views.generic import ListView, DetailView, DeleteView
from django.urls import reverse_lazy
from django.contrib.contenttypes.models import ContentType
from django.http import JsonResponse
from .models import Quiz, Question, QuizAttempt
from apps.summaries.ai_service import AIService
from apps.uploads.models import Note
from apps.videos.models import VideoTranscript

@login_required
def generate_quiz(request, content_type, object_id):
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
    
    # Check if quiz already exists
    existing_quiz = Quiz.objects.filter(
        user=request.user,
        content_type=ct,
        object_id=object_id
    ).first()
    
    if existing_quiz:
        messages.info(request, 'Quiz already exists for this content')
        return redirect('quizzes:detail', pk=existing_quiz.pk)
    
    # Generate quiz
    ai_service = AIService()
    quiz_data = ai_service.generate_quiz(source_text)
    
    if not quiz_data:
        messages.error(request, 'Could not generate quiz from this content')
        return redirect('dashboard:index')
    
    # Create quiz
    quiz = Quiz.objects.create(
        user=request.user,
        title=f"Quiz: {content_obj.title}",
        content_type=ct,
        object_id=object_id
    )
    
    # Create questions
    for q_data in quiz_data:
        options = q_data['options']

        # Pad options to length 4 if less than 4
        options += [''] * (4 - len(options))

        Question.objects.create(
            quiz=quiz,
            question_text=q_data['question'],
            option_a=options[0],
            option_b=options[1],
            option_c=options[2],
            option_d=options[3],
            correct_answer=q_data['correct_answer']
        )

    
    messages.success(request, f'Generated quiz with {len(quiz_data)} questions successfully!')
    return redirect('quizzes:detail', pk=quiz.pk)

class QuizListView(LoginRequiredMixin, ListView):
    model = Quiz
    template_name = 'quizzes/quiz_list.html'
    context_object_name = 'quizzes'
    paginate_by = 10
    
    def get_queryset(self):
        return Quiz.objects.filter(user=self.request.user)

class QuizDetailView(LoginRequiredMixin, DetailView):
    model = Quiz
    template_name = 'quizzes/quiz_detail.html'
    context_object_name = 'quiz'
    
    def get_queryset(self):
        return Quiz.objects.filter(user=self.request.user)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['attempts'] = self.object.attempts.filter(user=self.request.user)[:5]
        return context

@login_required
def take_quiz(request, pk):
    quiz = get_object_or_404(Quiz, pk=pk, user=request.user)
    questions = quiz.questions.all()
    
    if request.method == 'POST':
        # Process quiz submission
        answers = {}
        score = 0
        
        for question in questions:
            user_answer = request.POST.get(f'question_{question.id}')
            answers[question.id] = user_answer
            
            if user_answer == question.correct_answer:
                score += 1
        
        # Save attempt
        attempt = QuizAttempt.objects.create(
            user=request.user,
            quiz=quiz,
            score=score,
            total_questions=questions.count(),
            answers=answers
        )
        
        messages.success(request, f'Quiz completed! Your score: {score}/{questions.count()}')
        return redirect('quizzes:result', attempt_id=attempt.id)
    
    context = {
        'quiz': quiz,
        'questions': questions
    }
    print(request.POST)  
    
    return render(request, 'quizzes/take_quiz.html', context)

@login_required
def quiz_result(request, attempt_id):
    attempt = get_object_or_404(QuizAttempt, id=attempt_id, user=request.user)
    
    # Get questions with user answers
    questions_with_answers = []
    for question in attempt.quiz.questions.all():
        user_answer = attempt.answers.get(str(question.id))
        questions_with_answers.append({
            'question': question,
            'user_answer': user_answer,
            'is_correct': user_answer == question.correct_answer
        })
    
    context = {
        'attempt': attempt,
        'questions_with_answers': questions_with_answers
    }
    
    return render(request, 'quizzes/quiz_result.html', context)

class QuizDeleteView(LoginRequiredMixin, DeleteView):
    model = Quiz
    template_name = 'quizzes/quiz_confirm_delete.html'
    success_url = reverse_lazy('dashboard:index')
    
    def get_queryset(self):
        return Quiz.objects.filter(user=self.request.user)


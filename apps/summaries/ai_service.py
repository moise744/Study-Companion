
from transformers import pipeline
import logging
import re
import random
from typing import List, Dict, Optional

logger = logging.getLogger(__name__)

class AIService:
    def __init__(self):
        """Initialize AI service with local models only"""
        self.summarizer = None
        self._init_local_models()
        logger.info("AIService initialized with local models only")
    
    def _init_local_models(self):
        """Initialize local models for all AI tasks"""
        try:
            # Try to load the main summarization model
            logger.info("Loading local summarization model (this may take a while on first run)...")
            self.summarizer = pipeline(
                "summarization", 
                model="facebook/bart-large-cnn",
                device=-1,  # Use CPU
                torch_dtype="auto"  # Optimize memory usage
            )
            logger.info("Local summarization model loaded successfully")
        except Exception as e:
            logger.warning(f"Failed to load BART model, trying lighter alternative: {e}")
            # Fallback to a smaller, faster model
            try:
                self.summarizer = pipeline(
                    "summarization", 
                    model="sshleifer/distilbart-cnn-12-6",  # Much smaller model (268MB)
                    device=-1
                )
                logger.info("Lightweight summarization model loaded successfully")
            except Exception as e2:
                logger.error(f"All local models failed: {e2}")
                self.summarizer = None
    
    def generate_summary(self, text: str, max_length: int = 300) -> str:
        """Generate summary using local model with intelligent fallback"""
        try:
            if self.summarizer:
                return self._local_summary(text, max_length)
            else:
                return self._emergency_summary(text, max_length)
        except Exception as e:
            logger.error(f"Error generating summary: {e}")
            return self._emergency_summary(text, max_length)
    
    def _local_summary(self, text: str, max_length: int) -> str:
        """Generate summary using local BART model"""
        # Clean the input text
        text = self._clean_text(text)
        
        # Handle very short text
        if len(text.split()) < 20:
            return text
        
        # Truncate text if too long for the model (BART has a 1024 token limit)
        max_input_words = 900  # Conservative limit
        words = text.split()
        if len(words) > max_input_words:
            text = ' '.join(words[:max_input_words])
            logger.info(f"Text truncated to {max_input_words} words for processing")
        
        try:
            # Adjust max_length based on model capabilities
            # BART-large-cnn works best with max_length between 50-142
            effective_max_length = min(max_length, 130)
            effective_min_length = min(30, effective_max_length // 3)
            
            summary = self.summarizer(
                text, 
                max_length=effective_max_length,
                min_length=effective_min_length,
                do_sample=False,
                truncation=True
            )
            
            result = summary[0]['summary_text'].strip()
            
            # If summary is too short compared to request, try extractive approach
            if len(result.split()) < max_length // 3:
                extractive = self._emergency_summary(text, max_length)
                if len(extractive.split()) > len(result.split()):
                    return f"{result} {extractive}"[:max_length*5]  # Rough char limit
            
            return result
            
        except Exception as e:
            logger.warning(f"BART summarization failed: {e}, using extractive method")
            return self._emergency_summary(text, max_length)
    
    def _clean_text(self, text: str) -> str:
        """Clean and prepare text for processing"""
        try:
            # Remove extra whitespace
            text = re.sub(r'\s+', ' ', text)
            # Remove very short sentences that might confuse the model
            sentences = re.split(r'[.!?]+', text)
            meaningful_sentences = [s.strip() for s in sentences if len(s.strip()) > 10]
            return '. '.join(meaningful_sentences)
        except Exception as e:
            logger.warning(f"Text cleaning failed: {e}, returning original text")
            return text.strip()
    
    def _emergency_summary(self, text: str, max_length: int) -> str:
        """Extractive summary as fallback when models fail"""
        sentences = re.split(r'[.!?]+', text)
        sentences = [s.strip() for s in sentences if len(s.strip()) > 15]
        
        if not sentences:
            return text[:max_length * 5]  # Rough character estimate
        
        # Score sentences by position and length (simple heuristic)
        scored_sentences = []
        for i, sentence in enumerate(sentences):
            score = 0
            # Earlier sentences get higher scores
            score += max(0, 10 - i)
            # Moderate length sentences preferred
            word_count = len(sentence.split())
            if 10 <= word_count <= 25:
                score += 5
            # Sentences with keywords get bonus
            keywords = ['important', 'significant', 'key', 'main', 'primary', 'essential']
            if any(keyword in sentence.lower() for keyword in keywords):
                score += 3
            
            scored_sentences.append((score, sentence))
        
        # Sort by score and take top sentences
        scored_sentences.sort(reverse=True, key=lambda x: x[0])
        
        summary_sentences = []
        word_count = 0
        
        for score, sentence in scored_sentences:
            sentence_words = len(sentence.split())
            if word_count + sentence_words <= max_length:
                summary_sentences.append(sentence)
                word_count += sentence_words
            else:
                break
        
        # Reorder by original appearance
        original_order = []
        for sentence in sentences:
            if sentence in summary_sentences:
                original_order.append(sentence)
        
        return '. '.join(original_order) + '.' if original_order else sentences[0]
    
    def generate_flashcards(self, text: str, num_cards: int = 10) -> List[Dict[str, str]]:
        """Generate flashcards using local processing with better error handling"""
        logger.info(f"Starting flashcard generation with text length: {len(text) if text else 0}")
        
        try:
            # Enhanced input validation
            if not text:
                logger.error("No text provided for flashcard generation")
                return []
            
            if not isinstance(text, str):
                logger.error(f"Invalid text type: {type(text)}")
                return []
            
            text = text.strip()
            if len(text) < 50:
                logger.warning(f"Text too short for meaningful flashcard generation: {len(text)} characters")
                return []
            
            if num_cards <= 0:
                logger.error(f"Invalid number of cards requested: {num_cards}")
                return []
            
            logger.info(f"Generating {num_cards} flashcards from text of length {len(text)}")
            
            # Try enhanced method first
            try:
                result = self._enhanced_local_flashcards(text, num_cards)
                if result and len(result) > 0:
                    logger.info(f"Enhanced method generated {len(result)} flashcards")
                    return result
                else:
                    logger.warning("Enhanced method returned empty result")
            except Exception as e:
                logger.warning(f"Enhanced flashcard generation failed: {e}", exc_info=True)
            
            # Fallback to simple method
            try:
                result = self._simple_flashcards(text, num_cards)
                if result and len(result) > 0:
                    logger.info(f"Simple method generated {len(result)} flashcards")
                    return result
                else:
                    logger.warning("Simple method also returned empty result")
            except Exception as e:
                logger.error(f"Simple flashcard generation also failed: {e}", exc_info=True)
            
            # Last resort - create at least one basic flashcard
            logger.warning("All methods failed, creating emergency flashcard")
            return self._create_emergency_flashcard(text)
                
        except Exception as e:
            logger.error(f"Unexpected error in generate_flashcards: {e}", exc_info=True)
            return self._create_emergency_flashcard(text)
    
    def _create_emergency_flashcard(self, text: str) -> List[Dict[str, str]]:
        """Create a basic flashcard when all else fails"""
        try:
            words = text.split()[:20]  # First 20 words
            if len(words) >= 5:
                return [{
                    'question': f"What is the main topic of this content?",
                    'answer': f"The content discusses: {' '.join(words[:10])}..."
                }]
            return [{
                'question': "What does this content contain?",
                'answer': "Educational content for study purposes"
            }]
        except:
            return []
        
    def _enhanced_local_flashcards(self, text: str, num_cards: int) -> List[Dict[str, str]]:
        """Enhanced local flashcard generation with better error handling"""
        logger.info("Starting enhanced flashcard generation")
        
        try:
            flashcards = []
            
            # Clean text more safely
            try:
                cleaned_text = self._clean_text(text)
                if not cleaned_text:
                    cleaned_text = text.strip()
            except Exception as e:
                logger.warning(f"Text cleaning failed: {e}")
                cleaned_text = text.strip()
            
            # Split into sentences more safely
            try:
                sentences = re.split(r'[.!?]+', cleaned_text)
                sentences = [s.strip() for s in sentences if s.strip() and len(s.strip()) > 15]
            except Exception as e:
                logger.warning(f"Sentence splitting failed: {e}")
                # Fallback to simple split
                sentences = [s.strip() for s in cleaned_text.split('.') if s.strip() and len(s.strip()) > 15]
            
            if not sentences:
                logger.warning("No suitable sentences found after processing")
                return []
            
            logger.info(f"Found {len(sentences)} suitable sentences")
            
            # Strategy 1: Extract definitions and explanations (more robust)
            definition_patterns = [
                (r'(.+?)\s+is\s+(.+)', "What is {}?"),
                (r'(.+?)\s+are\s+(.+)', "What are {}?"),
                (r'(.+?)\s+means\s+(.+)', "What does {} mean?"),
                (r'(.+?):\s*(.+)', "What is {}?"),
            ]
            
            for sentence in sentences[:num_cards * 2]:  # Look at more sentences than we need
                if len(flashcards) >= num_cards:
                    break
                    
                try:
                    for pattern, question_template in definition_patterns:
                        try:
                            match = re.search(pattern, sentence, re.IGNORECASE)
                            if match and len(match.groups()) >= 2:
                                term = match.group(1).strip()
                                definition = match.group(2).strip()
                                
                                # More robust validation
                                if (term and definition and 
                                    3 < len(term) < 80 and 
                                    5 < len(definition) < 300 and
                                    not term.lower().startswith(('the', 'this', 'that', 'it'))):
                                    
                                    flashcards.append({
                                        'question': question_template.format(term),
                                        'answer': definition
                                    })
                                    logger.debug(f"Created definition flashcard: {term}")
                                    break
                        except Exception as pattern_error:
                            logger.debug(f"Pattern matching error: {pattern_error}")
                            continue
                except Exception as sentence_error:
                    logger.debug(f"Sentence processing error: {sentence_error}")
                    continue
            
            # Strategy 2: Fill-in-the-blank for remaining cards
            remaining_cards = max(0, num_cards - len(flashcards))
            logger.info(f"Need {remaining_cards} more cards, trying fill-in-the-blank")
            
            if remaining_cards > 0:
                try:
                    suitable_sentences = [s for s in sentences if 10 <= len(s.split()) <= 25]
                    
                    for sentence in suitable_sentences[:remaining_cards * 2]:
                        if len(flashcards) >= num_cards:
                            break
                        
                        try:
                            words = sentence.split()
                            # Choose meaningful words more carefully
                            important_words = []
                            skip_words = {'this', 'that', 'these', 'those', 'with', 'from', 'they', 
                                        'when', 'where', 'which', 'while', 'what', 'who', 'how'}
                            
                            for word in words:
                                if (len(word) > 4 and 
                                    word.lower() not in skip_words and
                                    word.isalpha() and
                                    not word.lower().startswith(('the', 'and', 'but'))):
                                    important_words.append(word)
                            
                            if important_words:
                                key_word = random.choice(important_words)
                                question = sentence.replace(key_word, "____", 1)
                                flashcards.append({
                                    'question': f"Fill in the blank: {question}",
                                    'answer': key_word
                                })
                                logger.debug(f"Created fill-in-the-blank flashcard: {key_word}")
                        except Exception as word_error:
                            logger.debug(f"Word processing error: {word_error}")
                            continue
                except Exception as strategy_error:
                    logger.warning(f"Fill-in-the-blank strategy failed: {strategy_error}")
            
            # If we still don't have enough, try simple method for the rest
            if len(flashcards) < max(1, num_cards // 2):
                logger.info("Enhanced method didn't generate enough cards, supplementing with simple method")
                try:
                    simple_cards = self._simple_flashcards(text, num_cards - len(flashcards))
                    if simple_cards:
                        flashcards.extend(simple_cards)
                except Exception as e:
                    logger.warning(f"Simple method supplement failed: {e}")
            
            final_cards = flashcards[:num_cards]
            logger.info(f"Enhanced method created {len(final_cards)} flashcards")
            return final_cards
            
        except Exception as e:
            logger.error(f"Enhanced flashcard generation failed completely: {e}", exc_info=True)
            return []
        
    def _simple_flashcards(self, text: str, num_cards: int) -> List[Dict[str, str]]:
        """Simplified and more robust flashcard generation"""
        logger.info("Starting simple flashcard generation")
        
        try:
            # Simple sentence splitting
            sentences = []
            for delimiter in ['. ', '! ', '? ']:
                if delimiter in text:
                    sentences = [s.strip() for s in text.split(delimiter) if s.strip()]
                    break
            
            if not sentences:
                sentences = [text.strip()]
            
            # Filter sentences
            good_sentences = []
            for sentence in sentences:
                if (sentence and 
                    20 <= len(sentence) <= 200 and 
                    len(sentence.split()) >= 5):
                    good_sentences.append(sentence)
            
            if not good_sentences:
                logger.warning("No good sentences found for simple flashcard generation")
                # Emergency fallback
                words = text.split()
                if len(words) >= 10:
                    return [{
                        'question': f"What is mentioned in this content?",
                        'answer': f"The content discusses {' '.join(words[1:min(len(words), 15)])}..."
                    }]
                return []
            
            flashcards = []
            for i, sentence in enumerate(good_sentences[:num_cards * 2]):
                if len(flashcards) >= num_cards:
                    break
                
                try:
                    words = sentence.split()
                    if len(words) >= 6:
                        # Pick a word from the middle portion
                        start_idx = len(words) // 4
                        end_idx = 3 * len(words) // 4
                        candidate_words = words[start_idx:end_idx]
                        
                        # Choose a substantial word
                        good_word = None
                        for word in candidate_words:
                            if len(word) > 3 and word.isalpha():
                                good_word = word
                                break
                        
                        if good_word:
                            question = sentence.replace(good_word, "____", 1)
                            flashcards.append({
                                'question': f"Fill in the blank: {question}",
                                'answer': good_word
                            })
                            logger.debug(f"Simple method created flashcard: {good_word}")
                except Exception as e:
                    logger.debug(f"Error processing sentence in simple method: {e}")
                    continue
            
            # If still no cards, create basic ones
            if not flashcards and text:
                words = text.split()
                if len(words) >= 5:
                    flashcards.append({
                        'question': f"What is the main topic discussed?",
                        'answer': f"The content covers topics related to {' '.join(words[:5])}..."
                    })
            
            logger.info(f"Simple method created {len(flashcards)} flashcards")
            return flashcards
            
        except Exception as e:
            logger.error(f"Simple flashcard generation failed: {e}", exc_info=True)
            return []  
    
    def generate_quiz(self, text: str, num_questions: int = 5) -> List[Dict]:
        """Generate quiz using local processing"""
        try:
            return self._enhanced_local_quiz(text, num_questions)
        except Exception as e:
            logger.error(f"Error generating quiz: {e}")
            return self._simple_quiz(text, num_questions)
    
    def _enhanced_local_quiz(self, text: str, num_questions: int) -> List[Dict]:
        """Enhanced local quiz generation with multiple question types"""
        questions = []
        text = self._clean_text(text)
        sentences = [s.strip() for s in re.split(r'[.!?]+', text) if len(s.strip()) > 20]
        
        question_types = ['fill_blank', 'definition', 'true_false', 'multiple_choice']
        
        for i, sentence in enumerate(sentences[:num_questions * 2]):
            if len(questions) >= num_questions:
                break
            
            words = sentence.split()
            if len(words) < 8:
                continue
            
            question_type = question_types[i % len(question_types)]
            
            if question_type == 'fill_blank':
                # Find important words (longer than 4 chars, not common words)
                important_words = [w for w in words if len(w) > 4 and w.isalpha() and 
                                 w.lower() not in ['this', 'that', 'these', 'those', 'with', 'from', 'they', 'because', 'through']]
                if important_words:
                    key_word = random.choice(important_words)
                    question_text = sentence.replace(key_word, "____", 1)
                    
                    # Generate distractors
                    distractors = self._generate_distractors(key_word, text)
                    options = [key_word] + distractors[:3]
                    random.shuffle(options)
                    
                    correct_index = options.index(key_word)
                    correct_letter = ['A', 'B', 'C', 'D'][correct_index]
                    
                    questions.append({
                        'question': f"Fill in the blank: {question_text}",
                        'options': options,
                        'correct_answer': correct_letter
                    })
            
            elif question_type == 'definition':
                # Look for definition patterns
                if ' is ' in sentence or ' are ' in sentence:
                    parts = sentence.split(' is ') if ' is ' in sentence else sentence.split(' are ')
                    if len(parts) == 2:
                        term = parts[0].strip()
                        definition = parts[1].strip()
                        if len(term) < 40 and len(definition) > 10:
                            # Generate definition distractors
                            fake_definitions = [
                                "a type of measurement system",
                                "a theoretical concept in science", 
                                "a method used in research",
                                "an approach to problem solving"
                            ]
                            options = [definition] + fake_definitions[:3]
                            random.shuffle(options)
                            
                            correct_index = options.index(definition)
                            correct_letter = ['A', 'B', 'C', 'D'][correct_index]
                            
                            questions.append({
                                'question': f"What is {term}?",
                                'options': options,
                                'correct_answer': correct_letter
                            })
            
            elif question_type == 'true_false':
                # Create a true statement from the original text
                questions.append({
                    'question': f"True or False: {sentence}",
                    'options': ['True', 'False'],
                    'correct_answer': 'A'  # Original statement is true
                })
        
        return questions[:num_questions]
    
    def _simple_quiz(self, text: str, num_questions: int) -> List[Dict]:
        """Simple fallback quiz generation"""
        sentences = [s.strip() for s in text.split('.') if len(s.strip()) > 25][:num_questions]
        questions = []
        
        for sentence in sentences:
            words = sentence.split()
            if len(words) > 8:
                # Simple fill-in-the-blank
                key_word_index = len(words) // 2
                key_word = words[key_word_index]
                
                if len(key_word) > 3:
                    question_text = sentence.replace(key_word, "____", 1)
                    
                    # Simple distractors
                    distractors = ['example', 'process', 'system']
                    options = [key_word] + distractors
                    random.shuffle(options)
                    
                    correct_index = options.index(key_word)
                    correct_letter = ['A', 'B', 'C', 'D'][correct_index]
                    
                    questions.append({
                        'question': f"Fill in the blank: {question_text}",
                        'options': options,
                        'correct_answer': correct_letter
                    })
        
        return questions
    
    def _generate_distractors(self, correct_word: str, text: str) -> List[str]:
        """Generate plausible distractors for multiple choice questions"""
        # Extract words of similar length and type
        words = re.findall(r'\b\w{3,}\b', text.lower())
        words = list(set(words))  # Remove duplicates
        
        # Filter words similar in length to the correct word
        similar_length_words = [w for w in words if 
                              abs(len(w) - len(correct_word)) <= 2 and 
                              w != correct_word.lower()]
        
        # Prefer words that are the same part of speech .
        if correct_word.endswith('ing'):
            similar_length_words = [w for w in similar_length_words if w.endswith('ing')] + similar_length_words
        elif correct_word.endswith('ed'):
            similar_length_words = [w for w in similar_length_words if w.endswith('ed')] + similar_length_words
        elif correct_word.endswith('tion'):
            similar_length_words = [w for w in similar_length_words if w.endswith('tion')] + similar_length_words
        
        # Add some generic distractors if not enough found
        generic_distractors = [
            'process', 'system', 'method', 'approach', 'technique', 'procedure',
            'concept', 'theory', 'principle', 'element', 'factor', 'aspect',
            'component', 'feature', 'characteristic', 'property'
        ]
        
        # Filter generic distractors by length similarity
        suitable_generics = [g for g in generic_distractors if 
                           abs(len(g) - len(correct_word)) <= 3 and 
                           g != correct_word.lower()]
        
        all_distractors = similar_length_words + suitable_generics
        
        # Remove duplicates and return top 3
        seen = set()
        unique_distractors = []
        for d in all_distractors:
            if d not in seen and len(unique_distractors) < 3:
                seen.add(d)
                unique_distractors.append(d)
        
        # Fill with generic ones if needed
        while len(unique_distractors) < 3:
            fallback_options = ['alternative', 'option', 'choice', 'variant', 'other']
            for fallback in fallback_options:
                if fallback not in unique_distractors:
                    unique_distractors.append(fallback)
                    break
        
        return unique_distractors[:3]
    
    def get_service_status(self) -> Dict[str, bool]:
        """Return the status of available services"""
        return {
            'local_summarization_available': self.summarizer is not None,
            'flashcard_generation_available': True,
            'quiz_generation_available': True,
            'fully_offline': True,
            'no_api_costs': True
        }
    
    def get_model_info(self) -> Dict[str, str]:
        """Get information about loaded models"""
        model_name = "None"
        if self.summarizer:
            model_name = getattr(self.summarizer.model, 'name_or_path', 'Unknown')
        
        return {
            'summarization_model': model_name,
            'model_type': 'Local Transformer Model',
            'cost': 'Free',
            'privacy': 'Complete - all processing done locally'
        }
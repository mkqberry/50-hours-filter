"""
Speaker identification module using speaker embeddings.
"""
import numpy as np
import os
from typing import Optional, List, Tuple
import hashlib
import pickle

try:
    from resemblyzer import VoiceEncoder, preprocess_wav
    from pathlib import Path
    RESEMBLYZER_AVAILABLE = True
except ImportError:
    RESEMBLYZER_AVAILABLE = False
    print("Warning: resemblyzer not available. Install with: pip install resemblyzer")

try:
    import soundfile as sf
    SOUNDFILE_AVAILABLE = True
except ImportError:
    SOUNDFILE_AVAILABLE = False
    print("Warning: soundfile not available. Install with: pip install soundfile")


class SpeakerIdentifier:
    """Identifies and clusters speakers based on voice embeddings."""
    
    def __init__(self, similarity_threshold: float = 0.75):
        """
        Initialize speaker identifier.
        
        Args:
            similarity_threshold: Cosine similarity threshold for speaker matching (0-1)
        """
        self.similarity_threshold = similarity_threshold
        self.voice_encoder = None
        self.speaker_embeddings = {}  # speaker_id -> embedding vector
        
        if RESEMBLYZER_AVAILABLE:
            try:
                self.voice_encoder = VoiceEncoder()
            except Exception as e:
                print(f"Warning: Could not initialize VoiceEncoder: {e}")
                self.voice_encoder = None
    
    def extract_embedding(self, audio_path: str) -> Optional[np.ndarray]:
        """
        Extract speaker embedding from audio file.
        
        Args:
            audio_path: Path to audio file
            
        Returns:
            Embedding vector or None if extraction fails
        """
        if not self.voice_encoder:
            # Fallback: use file hash as speaker ID if resemblyzer not available
            return None
        
        try:
            if not os.path.exists(audio_path):
                return None
            
            # Load and preprocess audio
            wav = preprocess_wav(Path(audio_path))
            
            # Extract embedding
            embedding = self.voice_encoder.embed_utterance(wav)
            return embedding
        except Exception as e:
            print(f"Error extracting embedding from {audio_path}: {e}")
            return None
    
    def identify_speaker(self, embedding: np.ndarray, 
                        existing_speakers: Optional[dict] = None) -> Tuple[str, bool]:
        """
        Identify speaker from embedding.
        
        Args:
            embedding: Speaker embedding vector
            existing_speakers: Dictionary of existing speaker_id -> embedding
            
        Returns:
            Tuple of (speaker_id, is_new_speaker)
        """
        if existing_speakers is None:
            existing_speakers = self.speaker_embeddings
        
        if len(existing_speakers) == 0:
            # First speaker
            speaker_id = self._generate_speaker_id(embedding)
            self.speaker_embeddings[speaker_id] = embedding
            return speaker_id, True
        
        # Find best matching speaker
        best_match_id = None
        best_similarity = -1.0
        
        for speaker_id, existing_embedding in existing_speakers.items():
            similarity = self._cosine_similarity(embedding, existing_embedding)
            if similarity > best_similarity:
                best_similarity = similarity
                best_match_id = speaker_id
        
        # Check if similarity is above threshold
        if best_similarity >= self.similarity_threshold:
            return best_match_id, False
        else:
            # New speaker
            speaker_id = self._generate_speaker_id(embedding)
            self.speaker_embeddings[speaker_id] = embedding
            return speaker_id, True
    
    def _cosine_similarity(self, vec1: np.ndarray, vec2: np.ndarray) -> float:
        """Calculate cosine similarity between two vectors."""
        dot_product = np.dot(vec1, vec2)
        norm1 = np.linalg.norm(vec1)
        norm2 = np.linalg.norm(vec2)
        
        if norm1 == 0 or norm2 == 0:
            return 0.0
        
        return dot_product / (norm1 * norm2)
    
    def _generate_speaker_id(self, embedding: np.ndarray) -> str:
        """Generate a unique speaker ID from embedding."""
        # Use hash of embedding as speaker ID
        embedding_bytes = embedding.tobytes()
        hash_obj = hashlib.md5(embedding_bytes)
        return f"spk_{hash_obj.hexdigest()[:12]}"
    
    def load_speaker_embeddings(self, embeddings_dict: dict):
        """Load existing speaker embeddings."""
        self.speaker_embeddings.update(embeddings_dict)
    
    def get_speaker_embedding(self, speaker_id: str) -> Optional[np.ndarray]:
        """Get embedding for a specific speaker."""
        return self.speaker_embeddings.get(speaker_id)
    
    def save_embeddings(self, filepath: str):
        """Save speaker embeddings to file."""
        with open(filepath, 'wb') as f:
            pickle.dump(self.speaker_embeddings, f)
    
    def load_embeddings(self, filepath: str):
        """Load speaker embeddings from file."""
        if os.path.exists(filepath):
            with open(filepath, 'rb') as f:
                self.speaker_embeddings = pickle.load(f)

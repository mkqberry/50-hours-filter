"""
Main processing engine that coordinates speaker identification and database updates.
"""
import os
from typing import List, Dict, Optional
from database import SpeakerDatabase
from speaker_identification import SpeakerIdentifier
from audio_processor import AudioProcessor
import numpy as np
import pickle


class SpeakerTrackingProcessor:
    """Main processor for tracking speakers and their audio durations."""
    
    def __init__(self, dataset_path: str, db_path: str = "speaker_tracking.db", 
                 similarity_threshold: float = 0.75):
        """
        Initialize the processor.
        
        Args:
            dataset_path: Path to ASR dataset directory
            db_path: Path to SQLite database
            similarity_threshold: Speaker matching threshold (0-1)
        """
        self.dataset_path = dataset_path
        self.db = SpeakerDatabase(db_path)
        self.audio_processor = AudioProcessor(dataset_path)
        self.speaker_identifier = SpeakerIdentifier(similarity_threshold)
        
        # Load existing speaker embeddings from database
        self._load_speaker_embeddings()
    
    def _load_speaker_embeddings(self):
        """Load existing speaker embeddings from database."""
        # Try to load embeddings from pickle file if exists
        embeddings_file = "speaker_embeddings.pkl"
        if os.path.exists(embeddings_file):
            try:
                self.speaker_identifier.load_embeddings(embeddings_file)
                print(f"Loaded speaker embeddings from {embeddings_file}")
            except Exception as e:
                print(f"Error loading embeddings: {e}")
        
        # Also try to load from database
        try:
            cursor = self.db.conn.cursor()
            cursor.execute("""
                SELECT speaker_id, embedding_vector 
                FROM speaker_embeddings
                ORDER BY created_at DESC
            """)
            for row in cursor.fetchall():
                speaker_id = row['speaker_id']
                embedding_bytes = row['embedding_vector']
                if embedding_bytes:
                    embedding = pickle.loads(embedding_bytes)
                    self.speaker_identifier.speaker_embeddings[speaker_id] = embedding
        except Exception as e:
            print(f"Error loading embeddings from database: {e}")
    
    def _save_speaker_embeddings(self):
        """Save speaker embeddings to file."""
        embeddings_file = "speaker_embeddings.pkl"
        try:
            self.speaker_identifier.save_embeddings(embeddings_file)
        except Exception as e:
            print(f"Error saving embeddings: {e}")
    
    def process_audio_file(self, audio_file: Dict) -> Optional[str]:
        """
        Process a single audio file and identify its speaker.
        
        Args:
            audio_file: Dictionary with audio file information
            
        Returns:
            Speaker ID or None if processing failed
        """
        file_path = audio_file['file_path']
        
        # Check if already processed
        if self.db.file_exists(file_path):
            # Get existing speaker_id
            cursor = self.db.conn.cursor()
            cursor.execute("SELECT speaker_id FROM audio_files WHERE file_path = ?", (file_path,))
            row = cursor.fetchone()
            if row:
                return row['speaker_id']
            return None
        
        # Extract speaker embedding
        embedding = self.speaker_identifier.extract_embedding(file_path)
        
        if embedding is None:
            # Fallback: use video_id as speaker_id if embedding extraction fails
            # This happens when resemblyzer is not available or extraction fails
            video_id = audio_file.get('video_id', 'unknown')
            speaker_id = f"spk_video_{video_id}"
            # Add speaker to database if not exists
            self.db.add_or_update_speaker(speaker_id)
        else:
            # Get existing speaker embeddings from database
            existing_speakers = {}
            speakers = self.db.get_all_speakers()
            for speaker in speakers:
                speaker_id_db = speaker['speaker_id']
                # Try to get embedding from identifier's cache
                emb = self.speaker_identifier.get_speaker_embedding(speaker_id_db)
                if emb is not None:
                    existing_speakers[speaker_id_db] = emb
            
            # Identify speaker
            speaker_id, is_new = self.speaker_identifier.identify_speaker(
                embedding, existing_speakers
            )
            
            if is_new:
                # Store embedding in database
                embedding_bytes = pickle.dumps(embedding)
                self.db.add_or_update_speaker(speaker_id, embedding_bytes)
        
        # Add audio file to database
        self.db.add_audio_file(
            file_path=file_path,
            speaker_id=speaker_id,
            duration_seconds=audio_file['duration_seconds'],
            video_id=audio_file.get('video_id'),
            segment_name=audio_file.get('segment_name')
        )
        
        return speaker_id
    
    def process_dataset(self, batch_size: int = 100, verbose: bool = True) -> Dict:
        """
        Process the entire dataset.
        
        Args:
            batch_size: Number of files to process before saving embeddings
            verbose: Print progress information
            
        Returns:
            Processing statistics
        """
        import sys
        if verbose:
            print("\n" + "="*80, flush=True)
            print("DATASET PROCESSING", flush=True)
            print("="*80, flush=True)
            print("Scanning dataset directory...", flush=True)
            sys.stdout.flush()
        
        audio_files = self.audio_processor.get_all_audio_files()
        total_files = len(audio_files)
        
        import sys
        if verbose:
            print(f"\nDataset Scan Results:", flush=True)
            print(f"  Total audio files found: {total_files}", flush=True)
            sys.stdout.flush()
            if total_files > 0:
                total_duration = sum(f.get('duration_seconds', 0) for f in audio_files)
                print(f"  Estimated total duration: {total_duration/3600:.2f} hours ({total_duration:.2f} seconds)", flush=True)
                sys.stdout.flush()
            
            # Check how many are already processed
            print("  Checking which files are already processed...", flush=True)
            sys.stdout.flush()
            already_processed = sum(1 for f in audio_files if self.db.file_exists(f['file_path']))
            to_process = total_files - already_processed
            print(f"  Already processed: {already_processed}", flush=True)
            print(f"  Files to process: {to_process}", flush=True)
            print(f"\nStarting processing...", flush=True)
            sys.stdout.flush()
        
        processed = 0
        skipped = 0
        errors = 0
        total_duration_processed = 0.0
        
        for i, audio_file in enumerate(audio_files):
            try:
                # Check if already processed
                if self.db.file_exists(audio_file['file_path']):
                    skipped += 1
                    if verbose and (i + 1) % 100 == 0:
                        import sys
                        progress_pct = (i + 1) / total_files * 100
                        print(f"Progress: {i+1}/{total_files} ({progress_pct:.1f}%) | "
                              f"Processed: {processed} | Skipped: {skipped} | Errors: {errors}", flush=True)
                        sys.stdout.flush()
                    continue
                
                speaker_id = self.process_audio_file(audio_file)
                if speaker_id:
                    processed += 1
                    total_duration_processed += audio_file.get('duration_seconds', 0)
                else:
                    errors += 1
                
                # Save embeddings periodically
                if (i + 1) % batch_size == 0:
                    self._save_speaker_embeddings()
                    if verbose:
                        import sys
                        progress_pct = (i + 1) / total_files * 100
                        print(f"Progress: {i+1}/{total_files} ({progress_pct:.1f}%) | "
                              f"Processed: {processed} | Skipped: {skipped} | Errors: {errors} | "
                              f"Duration: {total_duration_processed/3600:.2f}h", flush=True)
                        sys.stdout.flush()
            
            except Exception as e:
                errors += 1
                if verbose and errors <= 10:  # Only show first 10 errors
                    import sys
                    print(f"Error processing {audio_file.get('file_path', 'unknown')}: {e}", flush=True)
                    sys.stdout.flush()
                continue
        
        # Final save
        self._save_speaker_embeddings()
        
        import sys
        if verbose:
            print(f"\n" + "="*80, flush=True)
            print("PROCESSING COMPLETE", flush=True)
            print("="*80, flush=True)
            print(f"Total files in dataset: {total_files}", flush=True)
            print(f"Newly processed: {processed}", flush=True)
            print(f"Already processed (skipped): {skipped}", flush=True)
            print(f"Errors: {errors}", flush=True)
            print(f"Total duration processed: {total_duration_processed/3600:.2f} hours", flush=True)
            sys.stdout.flush()
            
            # Get final statistics
            final_stats = self.db.get_speaker_statistics()
            print(f"\nFinal Database Statistics:", flush=True)
            print(f"  Total speakers: {final_stats['total_speakers']}", flush=True)
            print(f"  Total files in database: {final_stats['total_files']}", flush=True)
            print(f"  Total hours in database: {final_stats['total_hours']:.2f}", flush=True)
            sys.stdout.flush()
        
        return {
            'total_files': total_files,
            'processed': processed,
            'skipped': skipped,
            'errors': errors,
            'total_duration_processed': total_duration_processed
        }
    
    def get_quota_status(self, quota_hours: float = 50.0) -> Dict:
        """
        Get status of speakers regarding the 50-hour quota.
        
        Args:
            quota_hours: Quota in hours (default 50)
            
        Returns:
            Dictionary with quota status information
        """
        stats = self.db.get_speaker_statistics()
        below_quota = self.db.get_speakers_below_quota(quota_hours)
        above_quota = self.db.get_speakers_above_quota(quota_hours)
        
        return {
            'total_speakers': stats['total_speakers'],
            'speakers_below_quota': len(below_quota),
            'speakers_above_quota': len(above_quota),
            'total_hours': stats['total_hours'],
            'below_quota_list': below_quota,
            'above_quota_list': above_quota,
            'quota_hours': quota_hours
        }
    
    def close(self):
        """Close database and save embeddings."""
        self._save_speaker_embeddings()
        self.db.close()

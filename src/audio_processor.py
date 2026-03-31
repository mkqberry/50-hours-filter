"""
Audio file processor that scans metadata and processes audio files.
"""
import os
import json
from pathlib import Path
from typing import List, Dict, Optional, Tuple
import soundfile as sf


class AudioProcessor:
    """Processes audio files and metadata from ASR dataset."""
    
    def __init__(self, dataset_path: str):
        """
        Initialize audio processor.
        
        Args:
            dataset_path: Path to the ASR dataset directory
        """
        self.dataset_path = Path(dataset_path)
    
    def scan_dataset(self) -> List[Dict]:
        """
        Scan the dataset directory and return all video directories.
        
        Returns:
            List of dictionaries with video directory information
        """
        video_dirs = []
        
        if not self.dataset_path.exists():
            print(f"Dataset path does not exist: {self.dataset_path}")
            return video_dirs
        
        for item in self.dataset_path.iterdir():
            if item.is_dir():
                metadata_file = item / "metadata.jsonl"
                wavs_dir = item / "wavs"
                
                if metadata_file.exists() and wavs_dir.exists():
                    # Extract video ID from directory name (format: "title [VIDEO_ID]")
                    dir_name = item.name
                    video_id = None
                    if '[' in dir_name and ']' in dir_name:
                        video_id = dir_name[dir_name.rindex('[')+1:dir_name.rindex(']')]
                    
                    video_dirs.append({
                        'directory': str(item),
                        'video_id': video_id,
                        'metadata_file': str(metadata_file),
                        'wavs_dir': str(wavs_dir)
                    })
        
        return video_dirs
    
    def parse_metadata(self, metadata_file: str) -> List[Dict]:
        """
        Parse metadata.jsonl file.
        
        Args:
            metadata_file: Path to metadata.jsonl file
            
        Returns:
            List of metadata entries
        """
        entries = []
        
        if not os.path.exists(metadata_file):
            return entries
        
        try:
            with open(metadata_file, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            entry = json.loads(line)
                            entries.append(entry)
                        except json.JSONDecodeError as e:
                            print(f"Error parsing JSON line in {metadata_file}: {e}")
                            continue
        except Exception as e:
            print(f"Error reading metadata file {metadata_file}: {e}")
        
        return entries
    
    def get_audio_duration(self, audio_path: str) -> Optional[float]:
        """
        Get duration of audio file in seconds.
        
        Args:
            audio_path: Path to audio file
            
        Returns:
            Duration in seconds or None if error
        """
        if not os.path.exists(audio_path):
            return None
        
        try:
            # Try to get duration from metadata first
            # If not available, read the file
            info = sf.info(audio_path)
            duration = info.duration
            return duration
        except Exception as e:
            print(f"Error getting duration for {audio_path}: {e}")
            return None
    
    def process_video_directory(self, video_dir: Dict) -> List[Dict]:
        """
        Process a single video directory and return all audio file information.
        
        Args:
            video_dir: Dictionary with video directory information
            
        Returns:
            List of audio file information dictionaries
        """
        audio_files = []
        
        # Parse metadata
        metadata_entries = self.parse_metadata(video_dir['metadata_file'])
        wavs_dir = Path(video_dir['wavs_dir'])
        
        for entry in metadata_entries:
            file_name = entry.get('file', '')
            duration = entry.get('duration', None)
            segment_name = file_name.replace('.wav', '')
            
            audio_path = wavs_dir / file_name
            
            # If duration not in metadata, get it from file
            if duration is None or duration == 0:
                duration = self.get_audio_duration(str(audio_path))
            
            if duration and duration > 0:
                audio_files.append({
                    'file_path': str(audio_path),
                    'relative_path': str(audio_path.relative_to(self.dataset_path)),
                    'duration_seconds': duration,
                    'video_id': video_dir['video_id'],
                    'segment_name': segment_name,
                    'file_name': file_name
                })
        
        return audio_files
    
    def get_all_audio_files(self) -> List[Dict]:
        """
        Get all audio files from the dataset.
        
        Returns:
            List of all audio file information
        """
        import sys
        all_files = []
        video_dirs = self.scan_dataset()
        
        print(f"Found {len(video_dirs)} video directories", flush=True)
        sys.stdout.flush()
        
        for idx, video_dir in enumerate(video_dirs):
            if (idx + 1) % 100 == 0 or idx == 0:
                print(f"Processing video directory {idx + 1}/{len(video_dirs)}: {video_dir.get('video_id', 'unknown')}...", flush=True)
                sys.stdout.flush()
            try:
                files = self.process_video_directory(video_dir)
                all_files.extend(files)
            except Exception as e:
                print(f"Error processing directory {video_dir['directory']}: {e}", flush=True)
                sys.stdout.flush()
                continue
        
        print(f"Scan complete: Found {len(all_files)} audio files total", flush=True)
        sys.stdout.flush()
        return all_files

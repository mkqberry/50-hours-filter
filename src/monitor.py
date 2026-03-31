"""
Directory monitoring system for continuous updates.
"""
import time
import os
from pathlib import Path
from typing import Optional
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileSystemEvent
from processor import SpeakerTrackingProcessor


class AudioFileHandler(FileSystemEventHandler):
    """Handler for file system events related to audio files."""
    
    def __init__(self, processor: SpeakerTrackingProcessor):
        """
        Initialize handler.
        
        Args:
            processor: SpeakerTrackingProcessor instance
        """
        self.processor = processor
        self.processed_files = set()
    
    def on_created(self, event: FileSystemEvent):
        """Handle file creation events."""
        if not event.is_directory:
            self._process_file(event.src_path)
    
    def on_modified(self, event: FileSystemEvent):
        """Handle file modification events."""
        if not event.is_directory:
            self._process_file(event.src_path)
    
    def _process_file(self, file_path: str):
        """Process a file if it's a relevant audio or metadata file."""
        path = Path(file_path)
        
        # Check if it's a metadata.jsonl file
        if path.name == "metadata.jsonl":
            # Process the entire video directory
            video_dir = path.parent
            self._process_video_directory(str(video_dir))
        
        # Check if it's a wav file
        elif path.suffix.lower() == '.wav' and path.parent.name == 'wavs':
            # Process the audio file
            self._process_audio_file(file_path)
    
    def _process_video_directory(self, video_dir: str):
        """Process all files in a video directory."""
        try:
            video_dirs = self.processor.audio_processor.scan_dataset()
            for vdir in video_dirs:
                if vdir['directory'] == video_dir:
                    audio_files = self.processor.audio_processor.process_video_directory(vdir)
                    for audio_file in audio_files:
                        if audio_file['file_path'] not in self.processed_files:
                            self.processor.process_audio_file(audio_file)
                            self.processed_files.add(audio_file['file_path'])
        except Exception as e:
            print(f"Error processing video directory {video_dir}: {e}")
    
    def _process_audio_file(self, file_path: str):
        """Process a single audio file."""
        try:
            # Get file info
            duration = self.processor.audio_processor.get_audio_duration(file_path)
            if duration and duration > 0:
                # Extract video_id from path
                path = Path(file_path)
                video_dir = path.parent.parent
                video_id = None
                if '[' in video_dir.name and ']' in video_dir.name:
                    video_id = video_dir.name[video_dir.name.rindex('[')+1:video_dir.name.rindex(']')]
                
                audio_file = {
                    'file_path': file_path,
                    'duration_seconds': duration,
                    'video_id': video_id,
                    'segment_name': path.stem
                }
                
                if file_path not in self.processed_files:
                    self.processor.process_audio_file(audio_file)
                    self.processed_files.add(file_path)
        except Exception as e:
            print(f"Error processing audio file {file_path}: {e}")


class DirectoryMonitor:
    """Monitors directory for changes and processes new files."""
    
    def __init__(self, dataset_path: str, processor: SpeakerTrackingProcessor, 
                 check_interval: float = 60.0):
        """
        Initialize directory monitor.
        
        Args:
            dataset_path: Path to dataset directory to monitor
            processor: SpeakerTrackingProcessor instance
            check_interval: Interval in seconds for periodic full scans
        """
        self.dataset_path = dataset_path
        self.processor = processor
        self.check_interval = check_interval
        self.observer = None
        self.running = False
    
    def start(self):
        """Start monitoring the directory."""
        event_handler = AudioFileHandler(self.processor)
        self.observer = Observer()
        self.observer.schedule(event_handler, self.dataset_path, recursive=True)
        self.observer.start()
        self.running = True
        
        print(f"Started monitoring directory: {self.dataset_path}")
        print(f"Periodic full scan interval: {self.check_interval} seconds")
        
        try:
            while self.running:
                time.sleep(self.check_interval)
                # Periodic full scan
                print("\nPerforming periodic full scan...")
                self.processor.process_dataset(batch_size=100, verbose=False)
                print("Periodic scan complete.")
        except KeyboardInterrupt:
            self.stop()
    
    def stop(self):
        """Stop monitoring."""
        if self.observer:
            self.observer.stop()
            self.observer.join()
        self.running = False
        print("Stopped monitoring directory.")

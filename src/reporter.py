"""
Reporting module for displaying speaker quota status.
"""
import os
from pathlib import Path
from typing import Dict, List, Optional
from database import SpeakerDatabase
from audio_processor import AudioProcessor


class QuotaReporter:
    """Generates reports about speaker quota status."""
    
    def __init__(self, db_path: str = "speaker_tracking.db", dataset_path: Optional[str] = None):
        """Initialize reporter with database."""
        self.db = SpeakerDatabase(db_path)
        self.dataset_path = dataset_path
    
    def get_dataset_statistics(self) -> Dict:
        """Get statistics about the dataset directory."""
        if not self.dataset_path or not os.path.exists(self.dataset_path):
            return {
                'total_video_dirs': 0,
                'total_wav_files': 0,
                'total_metadata_files': 0,
                'total_duration_estimate': 0.0
            }
        
        processor = AudioProcessor(self.dataset_path)
        video_dirs = processor.scan_dataset()
        
        total_wav_files = 0
        total_duration = 0.0
        
        for video_dir in video_dirs:
            audio_files = processor.process_video_directory(video_dir)
            total_wav_files += len(audio_files)
            total_duration += sum(f.get('duration_seconds', 0) for f in audio_files)
        
        return {
            'total_video_dirs': len(video_dirs),
            'total_wav_files': total_wav_files,
            'total_metadata_files': len(video_dirs),  # One metadata.jsonl per video dir
            'total_duration_estimate': total_duration,
            'total_duration_hours_estimate': total_duration / 3600.0
        }
    
    def print_summary(self, quota_hours: float = 50.0, show_dataset_stats: bool = True):
        """Print summary of speaker quota status."""
        stats = self.db.get_speaker_statistics()
        below_quota = self.db.get_speakers_below_quota(quota_hours)
        above_quota = self.db.get_speakers_above_quota(quota_hours)
        
        print("\n" + "="*80)
        print("SPEAKER QUOTA STATUS REPORT")
        print("="*80)
        
        # Show dataset statistics if available
        dataset_stats = None
        if show_dataset_stats and self.dataset_path:
            dataset_stats = self.get_dataset_statistics()
            print(f"\n{'='*80}")
            print("DATASET STATISTICS (From File System):")
            print(f"{'='*80}")
            print(f"  Dataset Path: {self.dataset_path}")
            print(f"  Total Video Directories: {dataset_stats['total_video_dirs']}")
            print(f"  Total WAV Files Found: {dataset_stats['total_wav_files']}")
            print(f"  Total Metadata Files: {dataset_stats['total_metadata_files']}")
            print(f"  Estimated Total Duration: {dataset_stats['total_duration_hours_estimate']:.2f} hours ({dataset_stats['total_duration_estimate']:.2f} seconds)")
            print(f"  Processing Status: {stats['total_files']}/{dataset_stats['total_wav_files']} files processed ({100*stats['total_files']/max(dataset_stats['total_wav_files'], 1):.1f}%)")
        
        print(f"\n{'='*80}")
        print("PROCESSED DATA STATISTICS (From Database):")
        print(f"{'='*80}")
        print(f"  Quota Target: {quota_hours} hours per speaker")
        print(f"  Total Speakers Identified: {stats['total_speakers']}")
        print(f"  Total Audio Files Processed: {stats['total_files']}")
        print(f"  Total Hours Processed: {stats['total_hours']:.2f}")
        
        print(f"\n{'='*80}")
        print("QUOTA STATUS:")
        print(f"{'='*80}")
        print(f"  Speakers Above Quota (≥{quota_hours}h): {len(above_quota)}")
        print(f"  Speakers Below Quota (<{quota_hours}h): {len(below_quota)}")
        
        # Show helpful message if no data has been processed
        if stats['total_files'] == 0 and dataset_stats and dataset_stats.get('total_wav_files', 0) > 0:
            print(f"\n{'='*80}")
            print("⚠️  NO DATA PROCESSED YET")
            print(f"{'='*80}")
            print(f"  The dataset contains {dataset_stats['total_wav_files']} WAV files, but none have been processed yet.")
            print(f"  To start processing, run:")
            print(f"    python3 main.py --mode process")
            print(f"  Or use full mode to process and then monitor:")
            print(f"    python3 main.py --mode full")
        
        if below_quota:
            print(f"\n{'='*80}")
            print("SPEAKERS BELOW QUOTA (Need More Audio):")
            print(f"{'='*80}")
            print(f"{'Speaker ID':<20} {'Hours':<10} {'Files':<10} {'Remaining':<15}")
            print("-"*80)
            for speaker in below_quota[:20]:  # Show top 20
                remaining = quota_hours - speaker['total_duration_hours']
                print(f"{speaker['speaker_id']:<20} "
                      f"{speaker['total_duration_hours']:<10.2f} "
                      f"{speaker['file_count']:<10} "
                      f"{remaining:<15.2f}")
            if len(below_quota) > 20:
                print(f"... and {len(below_quota) - 20} more speakers")
        
        if above_quota:
            print(f"\n{'='*80}")
            print("SPEAKERS ABOVE QUOTA (Quota Met):")
            print(f"{'='*80}")
            print(f"{'Speaker ID':<20} {'Hours':<10} {'Files':<10} {'Excess':<15}")
            print("-"*80)
            for speaker in above_quota[:10]:  # Show top 10
                excess = speaker['total_duration_hours'] - quota_hours
                print(f"{speaker['speaker_id']:<20} "
                      f"{speaker['total_duration_hours']:<10.2f} "
                      f"{speaker['file_count']:<10} "
                      f"{excess:<15.2f}")
            if len(above_quota) > 10:
                print(f"... and {len(above_quota) - 10} more speakers")
        
        print("\n" + "="*80)
    
    def get_speaker_details(self, speaker_id: str) -> Dict:
        """Get detailed information about a specific speaker."""
        speaker = self.db.get_speaker_by_id(speaker_id)
        if not speaker:
            return None
        
        cursor = self.db.conn.cursor()
        cursor.execute("""
            SELECT file_path, duration_seconds, video_id, segment_name
            FROM audio_files
            WHERE speaker_id = ?
            ORDER BY processed_at DESC
            LIMIT 100
        """, (speaker_id,))
        
        recent_files = [dict(row) for row in cursor.fetchall()]
        
        return {
            'speaker': speaker,
            'recent_files': recent_files
        }
    
    def export_csv(self, output_file: str = "speaker_quota_report.csv", 
                   quota_hours: float = 50.0):
        """Export speaker quota report to CSV."""
        import csv
        
        speakers = self.db.get_all_speakers()
        
        with open(output_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow([
                'Speaker ID', 'Total Hours', 'Total Seconds', 'File Count',
                'Quota Status', 'Remaining/Excess Hours', 'Created At', 'Updated At'
            ])
            
            for speaker in speakers:
                hours = speaker['total_duration_hours']
                status = "ABOVE" if hours >= quota_hours else "BELOW"
                remaining_excess = abs(quota_hours - hours) if hours < quota_hours else (hours - quota_hours)
                
                writer.writerow([
                    speaker['speaker_id'],
                    f"{hours:.2f}",
                    f"{speaker['total_duration_seconds']:.2f}",
                    speaker['file_count'],
                    status,
                    f"{remaining_excess:.2f}",
                    speaker['created_at'],
                    speaker['updated_at']
                ])
        
        print(f"Report exported to {output_file}")
    
    def print_dataset_overview(self):
        """Print a quick overview of the dataset without processing."""
        if not self.dataset_path:
            print("No dataset path specified.")
            return
        
        print("\n" + "="*80)
        print("DATASET OVERVIEW")
        print("="*80)
        
        dataset_stats = self.get_dataset_statistics()
        db_stats = self.db.get_speaker_statistics()
        
        print(f"Dataset Path: {self.dataset_path}")
        print(f"\nFile System Statistics:")
        print(f"  Total Video Directories: {dataset_stats['total_video_dirs']}")
        print(f"  Total WAV Files: {dataset_stats['total_wav_files']}")
        print(f"  Total Metadata Files: {dataset_stats['total_metadata_files']}")
        print(f"  Estimated Total Duration: {dataset_stats['total_duration_hours_estimate']:.2f} hours")
        
        print(f"\nDatabase Statistics:")
        print(f"  Processed Files: {db_stats['total_files']}")
        print(f"  Identified Speakers: {db_stats['total_speakers']}")
        print(f"  Processed Duration: {db_stats['total_hours']:.2f} hours")
        
        if dataset_stats['total_wav_files'] > 0:
            progress = (db_stats['total_files'] / dataset_stats['total_wav_files']) * 100
            print(f"\nProcessing Progress: {progress:.1f}%")
            print(f"  Remaining: {dataset_stats['total_wav_files'] - db_stats['total_files']} files")
        
        print("\n" + "="*80)
        print("To process the dataset, run: python3 main.py --mode process")
        print("="*80)
    
    def close(self):
        """Close database connection."""
        self.db.close()

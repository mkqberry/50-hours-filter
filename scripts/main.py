#!/usr/bin/env python3
"""
Main entry point for the 50-hour speaker quota tracking system.
"""
import argparse
import sys
import os
from processor import SpeakerTrackingProcessor
from monitor import DirectoryMonitor
from reporter import QuotaReporter


def main():
    """Main function."""
    parser = argparse.ArgumentParser(
        description="Track audio duration per speaker and monitor 50-hour quota"
    )
    parser.add_argument(
        '--dataset-path',
        type=str,
        default='/storage/workspace/m00836648/ASR/ASR_youtube_dataset_wout/',
        help='Path to ASR dataset directory'
    )
    parser.add_argument(
        '--db-path',
        type=str,
        default='speaker_tracking.db',
        help='Path to SQLite database file'
    )
    parser.add_argument(
        '--quota-hours',
        type=float,
        default=50.0,
        help='Quota in hours per speaker (default: 50.0)'
    )
    parser.add_argument(
        '--similarity-threshold',
        type=float,
        default=0.75,
        help='Speaker similarity threshold (0-1, default: 0.75)'
    )
    parser.add_argument(
        '--mode',
        type=str,
        choices=['process', 'monitor', 'report', 'full'],
        default='full',
        help='Operation mode: process (one-time), monitor (continuous), report (show status), full (process then monitor)'
    )
    parser.add_argument(
        '--check-interval',
        type=float,
        default=3600.0,
        help='Interval in seconds for periodic scans in monitor mode (default: 3600 = 1 hour)'
    )
    parser.add_argument(
        '--export-csv',
        type=str,
        default=None,
        help='Export report to CSV file (optional)'
    )
    
    args = parser.parse_args()
    
    # Validate dataset path
    if not os.path.exists(args.dataset_path):
        print(f"Error: Dataset path does not exist: {args.dataset_path}")
        sys.exit(1)
    
    # Initialize processor
    import sys
    print("Initializing speaker tracking system...", flush=True)
    sys.stdout.flush()
    processor = SpeakerTrackingProcessor(
        dataset_path=args.dataset_path,
        db_path=args.db_path,
        similarity_threshold=args.similarity_threshold
    )
    
    import sys
    try:
        if args.mode in ['process', 'full']:
            print("\nProcessing dataset...", flush=True)
            sys.stdout.flush()
            stats = processor.process_dataset(batch_size=100, verbose=True)
            print(f"\nProcessing complete: {stats}", flush=True)
            sys.stdout.flush()
        
        if args.mode in ['report', 'full']:
            print("\nGenerating quota report...")
            reporter = QuotaReporter(db_path=args.db_path, dataset_path=args.dataset_path)
            reporter.print_summary(quota_hours=args.quota_hours, show_dataset_stats=True)
            
            if args.export_csv:
                reporter.export_csv(output_file=args.export_csv, quota_hours=args.quota_hours)
            
            reporter.close()
        
        if args.mode in ['monitor', 'full']:
            print("\nStarting directory monitoring...")
            monitor = DirectoryMonitor(
                dataset_path=args.dataset_path,
                processor=processor,
                check_interval=args.check_interval
            )
            monitor.start()
        
        if args.mode == 'report':
            # Just show report and exit
            pass
    
    except KeyboardInterrupt:
        print("\nInterrupted by user. Shutting down...")
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        processor.close()


if __name__ == '__main__':
    main()

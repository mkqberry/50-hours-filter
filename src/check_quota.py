#!/usr/bin/env python3
"""
Simple command-line tool to check if a video should be downloaded based on speaker quota.
"""
import sys
import argparse
from quota_checker import QuotaChecker


def main():
    parser = argparse.ArgumentParser(
        description="Check if a video should be downloaded based on speaker quota",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Check a single video
  python3 check_quota.py dQw4w9WgXcQ
  
  # Check with detailed output
  python3 check_quota.py dQw4w9WgXcQ --detailed
  
  # Use in shell script
  if python3 check_quota.py $VIDEO_ID; then
      download_video $VIDEO_ID
  fi
        """
    )
    parser.add_argument('video_id', help='Video ID to check')
    parser.add_argument('--db-path', default='speaker_tracking.db', 
                       help='Path to database (default: speaker_tracking.db)')
    parser.add_argument('--quota-hours', type=float, default=50.0,
                       help='Quota in hours (default: 50.0)')
    parser.add_argument('--detailed', '-d', action='store_true',
                       help='Show detailed information')
    parser.add_argument('--list-blocked', action='store_true',
                       help='List all speakers who have reached quota')
    parser.add_argument('--list-priority', type=int, metavar='N',
                       help='List top N speakers who need the most audio')
    
    args = parser.parse_args()
    
    checker = QuotaChecker(args.db_path, args.quota_hours)
    
    # List blocked speakers
    if args.list_blocked:
        blocked = checker.get_blocked_speakers()
        if blocked:
            print(f"\nSpeakers Above Quota (≥{args.quota_hours}h):")
            print("=" * 60)
            for speaker_id in sorted(blocked):
                hours = checker.get_speaker_hours(speaker_id)
                print(f"  {speaker_id}: {hours:.2f}h")
            print(f"\nTotal: {len(blocked)} speakers")
        else:
            print(f"No speakers have reached the quota of {args.quota_hours}h")
        checker.close()
        return
    
    # List priority speakers
    if args.list_priority:
        priority = checker.get_speakers_needing_audio(limit=args.list_priority)
        if priority:
            print(f"\nSpeakers Needing Audio (Top {args.list_priority}):")
            print("=" * 60)
            print(f"{'Speaker ID':<30} {'Hours':<10} {'Needs':<10}")
            print("-" * 60)
            for speaker in priority:
                needs = args.quota_hours - speaker['total_duration_hours']
                print(f"{speaker['speaker_id']:<30} {speaker['total_duration_hours']:<10.2f} {needs:<10.2f}")
        else:
            print("No speakers found")
        checker.close()
        return
    
    # Check specific video
    result = checker.check_video_id(args.video_id)
    
    if args.detailed:
        print(f"\nQuota Check for Video ID: {args.video_id}")
        print("=" * 60)
        print(f"Speaker ID:        {result['speaker_id']}")
        print(f"Current Hours:      {result['current_hours']:.2f}")
        print(f"Quota Hours:        {result['quota_hours']:.2f}")
        print(f"Remaining Hours:    {result['remaining_hours']:.2f}")
        print(f"Can Download:       {'✅ YES' if result['can_download'] else '❌ NO'}")
        print(f"Reason:             {result['reason']}")
        print("=" * 60)
    else:
        if result['can_download']:
            print(f"✅ YES - Download allowed")
            print(f"   Speaker {result['speaker_id']} has {result['current_hours']:.2f}h (quota: {result['quota_hours']}h)")
            checker.close()
            sys.exit(0)
        else:
            print(f"❌ NO - Download blocked")
            print(f"   Speaker {result['speaker_id']} has {result['current_hours']:.2f}h (quota: {result['quota_hours']}h)")
            checker.close()
            sys.exit(1)
    
    checker.close()


if __name__ == '__main__':
    main()

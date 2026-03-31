#!/usr/bin/env python3
"""
Example integration script showing how to use quota_checker to prevent downloading
videos from speakers who have reached the 50-hour quota.

This demonstrates different approaches depending on your download system.
"""
import sys
from quota_checker import QuotaChecker, check_video_before_download, get_blocked_speakers_list
from processor import SpeakerTrackingProcessor


# ============================================================================
# APPROACH 1: Simple Video ID Check (Fastest)
# ============================================================================
# Use this if videos from the same source/channel are always the same speaker.
# This uses the fallback speaker_id format: spk_video_{video_id}

def should_download_video_by_id(video_id: str, db_path: str = "speaker_tracking.db") -> bool:
    """
    Check if a video should be downloaded based on video ID.
    
    Args:
        video_id: YouTube video ID or similar identifier
        db_path: Path to database
        
    Returns:
        True if should download, False if speaker has reached quota
    """
    return check_video_before_download(video_id, db_path)


# Example usage:
# if should_download_video_by_id("dQw4w9WgXcQ"):
#     download_video("dQw4w9WgXcQ")
# else:
#     print(f"Video {video_id} skipped - speaker has reached quota")


# ============================================================================
# APPROACH 2: Check with Detailed Information
# ============================================================================

def check_video_with_details(video_id: str, db_path: str = "speaker_tracking.db"):
    """
    Check video with detailed quota information.
    
    Returns:
        Dictionary with can_download, current_hours, remaining_hours, etc.
    """
    checker = QuotaChecker(db_path)
    result = checker.check_video_id(video_id)
    checker.close()
    return result


# Example usage:
# result = check_video_with_details("dQw4w9WgXcQ")
# if result['can_download']:
#     print(f"Downloading - Speaker has {result['current_hours']:.2f}h, needs {result['remaining_hours']:.2f}h more")
#     download_video("dQw4w9WgXcQ")
# else:
#     print(f"Skipping - {result['reason']}")


# ============================================================================
# APPROACH 3: Pre-download Sample Check (Most Accurate)
# ============================================================================
# Use this if you want to identify the speaker from a sample first.
# Requires downloading a small sample first, then checking quota.

def check_before_full_download(video_id: str, sample_audio_path: str, 
                               dataset_path: str, db_path: str = "speaker_tracking.db"):
    """
    Check quota by processing a sample audio file first.
    This is the most accurate method but requires a sample download.
    
    Args:
        video_id: Video ID
        sample_audio_path: Path to downloaded sample audio file
        dataset_path: Path to dataset directory
        db_path: Path to database
        
    Returns:
        Dictionary with quota check results
    """
    processor = SpeakerTrackingProcessor(
        dataset_path=dataset_path,
        db_path=db_path
    )
    
    checker = QuotaChecker(db_path)
    result = checker.check_speaker_by_audio_sample(sample_audio_path, processor)
    
    processor.close()
    checker.close()
    
    return result


# Example usage:
# 1. Download a small sample (e.g., first 30 seconds)
# sample_path = download_video_sample(video_id, duration=30)
# 
# 2. Check quota
# result = check_before_full_download(video_id, sample_path, dataset_path)
# 
# 3. Download full video if allowed
# if result['can_download']:
#     download_full_video(video_id)
# else:
#     print(f"Skipping full download: {result['reason']}")
#     delete_sample(sample_path)


# ============================================================================
# APPROACH 4: Maintain Blocked Speakers List
# ============================================================================
# Get a list of all blocked speakers and check against it.

def get_blocked_speakers(db_path: str = "speaker_tracking.db") -> list:
    """
    Get list of speaker IDs who have reached quota.
    Cache this list and refresh periodically.
    """
    return get_blocked_speakers_list(db_path)


# Example usage:
# blocked_speakers = get_blocked_speakers()  # Refresh every hour or so
# 
# # When processing a video:
# speaker_id = f"spk_video_{video_id}"
# if speaker_id in blocked_speakers:
#     print(f"Speaker {speaker_id} has reached quota, skipping download")
#     return
# 
# download_video(video_id)


# ============================================================================
# APPROACH 5: Priority-Based Downloading
# ============================================================================
# Download videos for speakers who need the most audio first.

def get_priority_speakers(limit: int = 10, db_path: str = "speaker_tracking.db"):
    """
    Get speakers who need the most audio (lowest hours first).
    Prioritize downloading videos for these speakers.
    """
    checker = QuotaChecker(db_path)
    priority = checker.get_speakers_needing_audio(limit=limit)
    checker.close()
    return priority


# Example usage:
# priority_speakers = get_priority_speakers(limit=20)
# for speaker in priority_speakers:
#     hours = speaker['total_duration_hours']
#     print(f"Speaker {speaker['speaker_id']}: {hours:.2f}h (needs {50-hours:.2f}h more)")
#     # Find and download videos for this speaker


# ============================================================================
# COMPLETE EXAMPLE: YouTube Download Script Integration
# ============================================================================

def example_youtube_download_with_quota_check(video_id: str, db_path: str = "speaker_tracking.db"):
    """
    Complete example showing how to integrate quota checking into a download script.
    """
    # Check quota before downloading
    checker = QuotaChecker(db_path)
    result = checker.check_video_id(video_id)
    
    if not result['can_download']:
        print(f"❌ Skipping video {video_id}")
        print(f"   Reason: {result['reason']}")
        print(f"   Speaker {result['speaker_id']} has {result['current_hours']:.2f}h (quota: {result['quota_hours']}h)")
        checker.close()
        return False
    
    print(f"✅ Downloading video {video_id}")
    print(f"   Speaker {result['speaker_id']} has {result['current_hours']:.2f}h")
    print(f"   Remaining: {result['remaining_hours']:.2f}h to reach quota")
    
    # Download the video (replace with your download function)
    # download_youtube_video(video_id)
    
    checker.close()
    return True


# ============================================================================
# COMMAND LINE INTERFACE
# ============================================================================

def main():
    """Command line interface for quota checking."""
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Check if a video should be downloaded based on speaker quota"
    )
    parser.add_argument('video_id', help='Video ID to check')
    parser.add_argument('--db-path', default='speaker_tracking.db', 
                       help='Path to database')
    parser.add_argument('--quota-hours', type=float, default=50.0,
                       help='Quota in hours (default: 50.0)')
    parser.add_argument('--detailed', action='store_true',
                       help='Show detailed information')
    
    args = parser.parse_args()
    
    checker = QuotaChecker(args.db_path, args.quota_hours)
    result = checker.check_video_id(args.video_id)
    
    if args.detailed:
        print(f"\nQuota Check for Video ID: {args.video_id}")
        print("=" * 60)
        print(f"Speaker ID:        {result['speaker_id']}")
        print(f"Current Hours:     {result['current_hours']:.2f}")
        print(f"Quota Hours:       {result['quota_hours']:.2f}")
        print(f"Remaining Hours:   {result['remaining_hours']:.2f}")
        print(f"Can Download:      {'YES' if result['can_download'] else 'NO'}")
        print(f"Reason:            {result['reason']}")
    else:
        if result['can_download']:
            print(f"YES - Download allowed (Speaker has {result['current_hours']:.2f}h)")
            sys.exit(0)
        else:
            print(f"NO - Download blocked (Speaker has {result['current_hours']:.2f}h, quota: {result['quota_hours']}h)")
            sys.exit(1)
    
    checker.close()


if __name__ == '__main__':
    main()

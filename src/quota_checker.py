"""
Quota checker utility for preventing downloads of videos from speakers who have reached quota.
"""
from typing import Optional, List, Dict, Set
from database import SpeakerDatabase
from processor import SpeakerTrackingProcessor
from audio_processor import AudioProcessor
import os
from pathlib import Path


class QuotaChecker:
    """
    Utility class to check if speakers have reached quota before downloading videos.
    """
    
    def __init__(self, db_path: str = "speaker_tracking.db", quota_hours: float = 50.0):
        """
        Initialize quota checker.
        
        Args:
            db_path: Path to SQLite database
            quota_hours: Quota in hours (default: 50.0)
        """
        self.db = SpeakerDatabase(db_path)
        self.quota_hours = quota_hours
        self._blocked_speakers_cache = None
    
    def is_speaker_above_quota(self, speaker_id: str) -> bool:
        """
        Check if a speaker has reached or exceeded the quota.
        
        Args:
            speaker_id: Speaker ID to check
            
        Returns:
            True if speaker has >= quota_hours, False otherwise
        """
        speaker = self.db.get_speaker_by_id(speaker_id)
        if speaker is None:
            return False
        return speaker['total_duration_hours'] >= self.quota_hours
    
    def get_speaker_hours(self, speaker_id: str) -> float:
        """
        Get total hours for a speaker.
        
        Args:
            speaker_id: Speaker ID
            
        Returns:
            Total hours (0.0 if speaker not found)
        """
        speaker = self.db.get_speaker_by_id(speaker_id)
        if speaker is None:
            return 0.0
        return speaker['total_duration_hours']
    
    def get_blocked_speakers(self, refresh: bool = False) -> Set[str]:
        """
        Get set of speaker IDs who have reached quota.
        Cached for performance.
        
        Args:
            refresh: Force refresh of cache
            
        Returns:
            Set of speaker IDs above quota
        """
        if self._blocked_speakers_cache is None or refresh:
            above_quota = self.db.get_speakers_above_quota(self.quota_hours)
            self._blocked_speakers_cache = {sp['speaker_id'] for sp in above_quota}
        return self._blocked_speakers_cache
    
    def check_video_id(self, video_id: str) -> Dict:
        """
        Check quota status for a video ID.
        Uses the fallback speaker_id format: spk_video_{video_id}
        
        This works if videos from the same source/channel are always the same speaker.
        
        Args:
            video_id: Video ID to check
            
        Returns:
            Dictionary with:
                - can_download: bool
                - speaker_id: str (the speaker_id that would be used)
                - current_hours: float
                - quota_hours: float
                - reason: str
        """
        speaker_id = f"spk_video_{video_id}"
        current_hours = self.get_speaker_hours(speaker_id)
        is_above = current_hours >= self.quota_hours
        
        return {
            'can_download': not is_above,
            'speaker_id': speaker_id,
            'current_hours': current_hours,
            'quota_hours': self.quota_hours,
            'remaining_hours': max(0, self.quota_hours - current_hours),
            'reason': 'Speaker has reached quota' if is_above else 'Speaker below quota'
        }
    
    def check_speaker_by_audio_sample(self, audio_file_path: str, 
                                      processor: Optional[SpeakerTrackingProcessor] = None) -> Dict:
        """
        Check quota by processing a sample audio file first.
        This identifies the speaker, then checks if they're above quota.
        
        Args:
            audio_file_path: Path to audio file to sample
            processor: Optional SpeakerTrackingProcessor instance
            
        Returns:
            Dictionary with quota check results
        """
        if processor is None:
            # Need dataset_path to create processor - this is a limitation
            raise ValueError("processor must be provided for audio sample checking")
        
        # Process the audio file to identify speaker
        from audio_processor import AudioProcessor
        audio_proc = processor.audio_processor
        
        duration = audio_proc.get_audio_duration(audio_file_path)
        if duration is None:
            return {
                'can_download': True,  # Default to allow if we can't check
                'speaker_id': None,
                'current_hours': 0.0,
                'quota_hours': self.quota_hours,
                'reason': 'Could not process audio file for speaker identification'
            }
        
        # Extract video_id from path if possible
        path = Path(audio_file_path)
        video_id = None
        if '[' in path.parent.parent.name and ']' in path.parent.parent.name:
            dir_name = path.parent.parent.name
            video_id = dir_name[dir_name.rindex('[')+1:dir_name.rindex(']')]
        
        audio_file = {
            'file_path': audio_file_path,
            'duration_seconds': duration,
            'video_id': video_id,
            'segment_name': path.stem
        }
        
        # Process to identify speaker (but don't add to DB yet)
        speaker_id = processor.process_audio_file(audio_file)
        
        if speaker_id is None:
            return {
                'can_download': True,
                'speaker_id': None,
                'current_hours': 0.0,
                'quota_hours': self.quota_hours,
                'reason': 'Could not identify speaker'
            }
        
        # Check quota for identified speaker
        current_hours = self.get_speaker_hours(speaker_id)
        is_above = current_hours >= self.quota_hours
        
        return {
            'can_download': not is_above,
            'speaker_id': speaker_id,
            'current_hours': current_hours,
            'quota_hours': self.quota_hours,
            'remaining_hours': max(0, self.quota_hours - current_hours),
            'reason': f'Speaker {speaker_id} has reached quota ({current_hours:.2f}h >= {self.quota_hours}h)' if is_above else f'Speaker {speaker_id} below quota ({current_hours:.2f}h < {self.quota_hours}h)'
        }
    
    def get_speakers_needing_audio(self, limit: Optional[int] = None) -> List[Dict]:
        """
        Get list of speakers who need more audio (below quota).
        Useful for prioritizing which speakers to download videos for.
        
        Args:
            limit: Maximum number of speakers to return (None for all)
            
        Returns:
            List of speaker dictionaries, sorted by hours (ascending - need most help first)
        """
        below_quota = self.db.get_speakers_below_quota(self.quota_hours)
        # Sort by hours ascending (speakers with least hours first)
        below_quota.sort(key=lambda x: x['total_duration_hours'])
        
        if limit:
            return below_quota[:limit]
        return below_quota
    
    def get_quota_summary(self) -> Dict:
        """
        Get summary of quota status.
        
        Returns:
            Dictionary with quota statistics
        """
        stats = self.db.get_speaker_statistics()
        above_quota = self.db.get_speakers_above_quota(self.quota_hours)
        below_quota = self.db.get_speakers_below_quota(self.quota_hours)
        
        return {
            'total_speakers': stats['total_speakers'],
            'speakers_above_quota': len(above_quota),
            'speakers_below_quota': len(below_quota),
            'quota_hours': self.quota_hours,
            'total_hours_processed': stats['total_hours']
        }
    
    def close(self):
        """Close database connection."""
        self.db.close()


def check_video_before_download(video_id: str, db_path: str = "speaker_tracking.db", 
                                quota_hours: float = 50.0) -> bool:
    """
    Convenience function to check if a video should be downloaded.
    
    Args:
        video_id: Video ID to check
        db_path: Path to database
        quota_hours: Quota in hours
        
    Returns:
        True if video should be downloaded (speaker below quota), False otherwise
    """
    checker = QuotaChecker(db_path, quota_hours)
    result = checker.check_video_id(video_id)
    checker.close()
    return result['can_download']


def get_blocked_speakers_list(db_path: str = "speaker_tracking.db", 
                             quota_hours: float = 50.0) -> List[str]:
    """
    Get list of speaker IDs who have reached quota.
    Useful for maintaining a blacklist.
    
    Args:
        db_path: Path to database
        quota_hours: Quota in hours
        
    Returns:
        List of speaker IDs above quota
    """
    checker = QuotaChecker(db_path, quota_hours)
    blocked = list(checker.get_blocked_speakers())
    checker.close()
    return blocked

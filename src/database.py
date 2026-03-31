"""
Database module for storing speaker information and audio file metadata.
"""
import sqlite3
import os
from typing import Optional, List, Dict, Tuple
from datetime import datetime


class SpeakerDatabase:
    """Database manager for speaker tracking system."""
    
    def __init__(self, db_path: str = "speaker_tracking.db"):
        """Initialize database connection and create tables if needed."""
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()
    
    def _create_tables(self):
        """Create database tables if they don't exist."""
        cursor = self.conn.cursor()
        
        # Speakers table: stores unique speaker information
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS speakers (
                speaker_id TEXT PRIMARY KEY,
                embedding_path TEXT,
                total_duration_hours REAL DEFAULT 0.0,
                total_duration_seconds REAL DEFAULT 0.0,
                file_count INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Audio files table: stores individual audio file metadata
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS audio_files (
                file_id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_path TEXT UNIQUE NOT NULL,
                speaker_id TEXT,
                duration_seconds REAL NOT NULL,
                video_id TEXT,
                segment_name TEXT,
                processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (speaker_id) REFERENCES speakers(speaker_id)
            )
        """)
        
        # Speaker embeddings table: stores speaker embedding vectors
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS speaker_embeddings (
                embedding_id INTEGER PRIMARY KEY AUTOINCREMENT,
                speaker_id TEXT NOT NULL,
                embedding_vector BLOB NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (speaker_id) REFERENCES speakers(speaker_id)
            )
        """)
        
        # Create indexes for better query performance
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_audio_files_speaker 
            ON audio_files(speaker_id)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_audio_files_path 
            ON audio_files(file_path)
        """)
        
        self.conn.commit()
    
    def add_or_update_speaker(self, speaker_id: str, embedding_vector: Optional[bytes] = None) -> str:
        """Add a new speaker or update existing one."""
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT OR IGNORE INTO speakers (speaker_id) 
            VALUES (?)
        """, (speaker_id,))
        
        if embedding_vector:
            cursor.execute("""
                INSERT INTO speaker_embeddings (speaker_id, embedding_vector)
                VALUES (?, ?)
            """, (speaker_id, embedding_vector))
        
        cursor.execute("""
            UPDATE speakers 
            SET updated_at = CURRENT_TIMESTAMP
            WHERE speaker_id = ?
        """, (speaker_id,))
        
        self.conn.commit()
        return speaker_id
    
    def add_audio_file(self, file_path: str, speaker_id: str, duration_seconds: float, 
                      video_id: Optional[str] = None, segment_name: Optional[str] = None) -> int:
        """Add an audio file record."""
        cursor = self.conn.cursor()
        try:
            cursor.execute("""
                INSERT INTO audio_files 
                (file_path, speaker_id, duration_seconds, video_id, segment_name)
                VALUES (?, ?, ?, ?, ?)
            """, (file_path, speaker_id, duration_seconds, video_id, segment_name))
            
            # Update speaker's total duration
            self._update_speaker_duration(speaker_id)
            
            self.conn.commit()
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            # File already exists, skip
            return -1
    
    def _update_speaker_duration(self, speaker_id: str):
        """Update total duration for a speaker."""
        cursor = self.conn.cursor()
        cursor.execute("""
            UPDATE speakers 
            SET total_duration_seconds = (
                SELECT COALESCE(SUM(duration_seconds), 0)
                FROM audio_files
                WHERE speaker_id = ?
            ),
            total_duration_hours = (
                SELECT COALESCE(SUM(duration_seconds), 0) / 3600.0
                FROM audio_files
                WHERE speaker_id = ?
            ),
            file_count = (
                SELECT COUNT(*)
                FROM audio_files
                WHERE speaker_id = ?
            ),
            updated_at = CURRENT_TIMESTAMP
            WHERE speaker_id = ?
        """, (speaker_id, speaker_id, speaker_id, speaker_id))
        self.conn.commit()
    
    def file_exists(self, file_path: str) -> bool:
        """Check if a file has already been processed."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT 1 FROM audio_files WHERE file_path = ?", (file_path,))
        return cursor.fetchone() is not None
    
    def get_speaker_by_id(self, speaker_id: str) -> Optional[Dict]:
        """Get speaker information by ID."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM speakers WHERE speaker_id = ?", (speaker_id,))
        row = cursor.fetchone()
        if row:
            return dict(row)
        return None
    
    def get_all_speakers(self) -> List[Dict]:
        """Get all speakers with their statistics."""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT * FROM speakers 
            ORDER BY total_duration_hours DESC
        """)
        return [dict(row) for row in cursor.fetchall()]
    
    def get_speakers_below_quota(self, quota_hours: float = 50.0) -> List[Dict]:
        """Get all speakers who haven't reached the quota."""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT * FROM speakers 
            WHERE total_duration_hours < ?
            ORDER BY total_duration_hours DESC
        """, (quota_hours,))
        return [dict(row) for row in cursor.fetchall()]
    
    def get_speakers_above_quota(self, quota_hours: float = 50.0) -> List[Dict]:
        """Get all speakers who have reached or exceeded the quota."""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT * FROM speakers 
            WHERE total_duration_hours >= ?
            ORDER BY total_duration_hours DESC
        """, (quota_hours,))
        return [dict(row) for row in cursor.fetchall()]
    
    def get_speaker_statistics(self) -> Dict:
        """Get overall statistics."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT COUNT(*) as total_speakers FROM speakers")
        total_speakers = cursor.fetchone()['total_speakers']
        
        cursor.execute("""
            SELECT 
                COUNT(*) as total_files,
                SUM(duration_seconds) as total_seconds,
                SUM(duration_seconds) / 3600.0 as total_hours
            FROM audio_files
        """)
        stats = cursor.fetchone()
        
        cursor.execute("""
            SELECT COUNT(*) as speakers_above_quota
            FROM speakers
            WHERE total_duration_hours >= 50.0
        """)
        above_quota = cursor.fetchone()['speakers_above_quota']
        
        return {
            'total_speakers': total_speakers,
            'total_files': stats['total_files'] or 0,
            'total_hours': stats['total_hours'] or 0.0,
            'speakers_above_quota': above_quota,
            'speakers_below_quota': total_speakers - above_quota
        }
    
    def close(self):
        """Close database connection."""
        self.conn.close()

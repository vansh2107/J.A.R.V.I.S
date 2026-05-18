import datetime
from datetime import datetime as dt_class, timedelta, timezone
import logging
from typing import Any, Dict, List, Optional, Union, Callable

logger = logging.getLogger("utilities.day_boundary")

class DayBoundaryManager:
    """
    Centralized Custom Day-Boundary System for the J.A.R.V.I.S + VERONICA cognitive ecosystem.
    
    Defines the start of a "new day" as 08:00 AM LOCAL TIME (24h: 8).
    
    Ensures that late-night sessions (e.g. from 11:30 PM to 03:00 AM) are treated as part of the
    SAME logical day rather than being split into separate calendar days.
    """
    
    DAY_START_HOUR = 8  # 08:00 AM Local Time

    @classmethod
    def get_local_timezone(cls) -> datetime.tzinfo:
        """
        Get the local system timezone.
        Uses system local timezone dynamically, allowing future timezone changes to be picked up.
        """
        return dt_class.now().astimezone().tzinfo

    @classmethod
    def get_now_aware(cls) -> datetime.datetime:
        """
        Get current time as a timezone-aware datetime in the local timezone.
        """
        return dt_class.now(timezone.utc).astimezone(cls.get_local_timezone())

    @classmethod
    def localize(cls, dt: datetime.datetime) -> datetime.datetime:
        """
        Localize a naive or aware datetime to the local timezone.
        If naive, treats it as local time.
        """
        if dt.tzinfo is None:
            # Naive: treat as local time and localize
            return dt.replace(tzinfo=cls.get_local_timezone())
        # Already aware: convert to local timezone
        return dt.astimezone(cls.get_local_timezone())

    @classmethod
    def get_logical_day(cls, dt: Optional[datetime.datetime] = None) -> datetime.date:
        """
        Get the logical date (as a datetime.date object) corresponding to dt.
        If dt is None, uses the current timezone-aware local time.
        
        Days are defined from 08:00 AM to 08:00 AM the next day.
        Times before 08:00 AM belong to the previous calendar day.
        """
        if dt is None:
            aware_dt = cls.get_now_aware()
        else:
            aware_dt = cls.localize(dt)

        if aware_dt.hour < cls.DAY_START_HOUR:
            # Before 08:00 AM local time — belongs to previous logical day
            return (aware_dt - timedelta(days=1)).date()
        return aware_dt.date()

    @classmethod
    def get_current_productivity_day(cls) -> str:
        """
        Get the current logical date in 'YYYY-MM-DD' format.
        """
        return cls.get_logical_day().strftime("%Y-%m-%d")

    @classmethod
    def is_new_logical_day(cls, last_active_date_str: str, current_dt: Optional[datetime.datetime] = None) -> bool:
        """
        Check if the current logical day has changed compared to last_active_date_str.
        Handles parsing of various date formats safely.
        """
        if not last_active_date_str:
            return True
        try:
            # Normalize and parse last active date (just YYYY-MM-DD)
            # Take the first 10 characters to handle timestamps
            last_date = dt_class.strptime(last_active_date_str[:10], "%Y-%m-%d").date()
        except Exception as e:
            logger.warning(f"Failed to parse last active date string '{last_active_date_str}': {e}")
            return True
            
        current_logical = cls.get_logical_day(current_dt)
        return current_logical > last_date

    @classmethod
    def get_day_boundary_timestamp(cls, logical_day: Union[datetime.date, str, datetime.datetime], boundary_hour: int = 8) -> datetime.datetime:
        """
        Get the timezone-aware datetime representing the start of a logical day (08:00:00 local time).
        """
        if isinstance(logical_day, str):
            try:
                parsed_date = dt_class.strptime(logical_day[:10], "%Y-%m-%d").date()
            except Exception as e:
                logger.error(f"Error parsing date string '{logical_day}': {e}")
                parsed_date = cls.get_logical_day()
        elif isinstance(logical_day, datetime.datetime):
            parsed_date = cls.get_logical_day(logical_day)
        elif isinstance(logical_day, datetime.date):
            parsed_date = logical_day
        else:
            raise TypeError("logical_day must be date, datetime, or YYYY-MM-DD string")

        local_tz = cls.get_local_timezone()
        # Combine the date with the start hour (08:00) in the local timezone
        boundary_naive = dt_class.combine(parsed_date, datetime.time(hour=boundary_hour, minute=0, second=0))
        return boundary_naive.replace(tzinfo=local_tz)

    @classmethod
    def is_same_logical_day(cls, dt1: datetime.datetime, dt2: datetime.datetime) -> bool:
        """
        Check if two datetime objects belong to the same logical day.
        """
        return cls.get_logical_day(dt1) == cls.get_logical_day(dt2)

    @classmethod
    def parse_to_aware_datetime(cls, ts: Union[float, int, str, datetime.datetime]) -> datetime.datetime:
        """
        Convert a raw timestamp (float, int epoch, ISO string, custom string, or datetime)
        into a timezone-aware local datetime.
        """
        if isinstance(ts, (float, int)):
            # Epoch timestamp
            return dt_class.fromtimestamp(ts, tz=timezone.utc).astimezone(cls.get_local_timezone())
        elif isinstance(ts, str):
            ts = ts.strip()
            # Try ISO formats
            for fmt in (
                "%Y-%m-%d %H:%M:%S.%f",
                "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%dT%H:%M:%S.%f%z",
                "%Y-%m-%dT%H:%M:%S%z",
                "%Y-%m-%dT%H:%M:%S.%f",
                "%Y-%m-%dT%H:%M:%S",
                "%Y-%m-%d",
            ):
                try:
                    dt = dt_class.strptime(ts, fmt)
                    return cls.localize(dt)
                except ValueError:
                    continue
            # Try to parse string as float epoch
            try:
                return dt_class.fromtimestamp(float(ts), tz=timezone.utc).astimezone(cls.get_local_timezone())
            except Exception:
                pass
            raise ValueError(f"Could not parse timestamp string: {ts}")
        elif isinstance(ts, datetime.datetime):
            return cls.localize(ts)
        else:
            raise TypeError(f"Unsupported timestamp type: {type(ts)}")

    @classmethod
    def group_by_logical_day(cls, items: List[Any], timestamp_key: Union[str, Callable[[Any], Any]] = "timestamp") -> Dict[str, List[Any]]:
        """
        Groups a list of items (dicts, objects, or tuples) by logical day.
        
        timestamp_key: Can be a dictionary key, object attribute, or a callable function to extract the timestamp.
                       The extracted timestamp can be an epoch float, ISO/formatted string, or datetime.
                       
        Returns a dictionary mapping YYYY-MM-DD logical days to a list of grouped items, sorted chronologically.
        """
        grouped = {}
        for item in items:
            try:
                # Extract timestamp
                if callable(timestamp_key):
                    ts_val = timestamp_key(item)
                elif isinstance(item, dict):
                    ts_val = item.get(timestamp_key) if hasattr(item, "get") else item[timestamp_key]
                else:
                    ts_val = getattr(item, timestamp_key)
                
                if ts_val is None:
                    continue

                # Parse to timezone-aware datetime and resolve logical day
                aware_dt = cls.parse_to_aware_datetime(ts_val)
                logical_day_str = cls.get_logical_day(aware_dt).strftime("%Y-%m-%d")
                
                grouped.setdefault(logical_day_str, []).append(item)
            except Exception as e:
                logger.error(f"Error grouping item '{item}' by logical day: {e}")
                
        # Sort keys chronologically
        sorted_grouped = {k: grouped[k] for k in sorted(grouped.keys())}
        return sorted_grouped

# Functional API mapping for easier imports and backwards-compatibility
def get_logical_day(dt: Optional[datetime.datetime] = None) -> datetime.date:
    return DayBoundaryManager.get_logical_day(dt)

def is_new_logical_day(last_active_date_str: str, current_dt: Optional[datetime.datetime] = None) -> bool:
    return DayBoundaryManager.is_new_logical_day(last_active_date_str, current_dt)

def get_day_boundary_timestamp(logical_day: Union[datetime.date, str, datetime.datetime], boundary_hour: int = 8) -> datetime.datetime:
    return DayBoundaryManager.get_day_boundary_timestamp(logical_day, boundary_hour)

def group_by_logical_day(items: List[Any], timestamp_key: Union[str, Callable[[Any], Any]] = "timestamp") -> Dict[str, List[Any]]:
    return DayBoundaryManager.group_by_logical_day(items, timestamp_key)

def get_current_productivity_day() -> str:
    return DayBoundaryManager.get_current_productivity_day()

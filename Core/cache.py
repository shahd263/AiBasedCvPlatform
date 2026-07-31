
from cachetools import TTLCache
import json

linkedin_job_cache = TTLCache(
    maxsize=500,   # max number of search queries
    ttl=60 * 5     # cache lives for 5 minutes
)



def build_cache_key(data: dict) -> str:
    return json.dumps(data, sort_keys=True)
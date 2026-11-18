"""Image request understanding: the ImageBrief (what the user asked for) and the prompt composer (what FLUX is told)."""
from .brief import parse_brief, TIERS, tier_size, native_size, ASPECTS, strip_meta, normalize_tier
from .compose import compose_prompt, brief_chips

__all__ = ['parse_brief', 'TIERS', 'tier_size', 'native_size', 'ASPECTS', 'strip_meta', 'normalize_tier',
           'compose_prompt', 'brief_chips']

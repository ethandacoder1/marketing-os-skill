// Made by tools/site.py from config/routing.json and mos/workspace.py. Do not edit.
window.MOS = {
 "routes": [
  {
   "desk": "What to fix first",
   "keywords": [
    "market",
    "diagnose",
    "what next",
    "bottleneck",
    "this week",
    "strategy",
    "plan",
    "prioritize"
   ],
   "skill": "startup-diagnosis",
   "output": "campaigns/<date>-diagnosis.md"
  },
  {
   "desk": "Brand and audience",
   "keywords": [
    "context",
    "positioning",
    "icp",
    "brand voice",
    "profile"
   ],
   "skill": "product-marketing",
   "output": "context.md draft"
  },
  {
   "desk": "Research",
   "keywords": [
    "research",
    "competitor",
    "competitors",
    "customers",
    "audience",
    "market intelligence"
   ],
   "skill": "customer-research",
   "output": "research/<date>-<topic>.md"
  },
  {
   "desk": "Social posts",
   "keywords": [
    "social",
    "post",
    "posts",
    "post kit",
    "posting kit",
    "caption",
    "captions",
    "hashtags",
    "cover image",
    "instagram",
    "tiktok",
    "linkedin",
    "carousel",
    "calendar",
    "content"
   ],
   "skill": "social",
   "output": "campaigns/<id>/social.md"
  },
  {
   "desk": "Communities",
   "keywords": [
    "organic",
    "community",
    "communities",
    "directory",
    "directories",
    "partnership",
    "partnerships",
    "creators",
    "reddit"
   ],
   "skill": "community-marketing",
   "output": "campaigns/<id>/opportunities.md"
  },
  {
   "desk": "Demo videos",
   "keywords": [
    "demo video",
    "video mode demo",
    "demo",
    "walkthrough",
    "screencast"
   ],
   "skill": "demo-video",
   "output": "assets/<campaign>/"
  },
  {
   "desk": "Video ads",
   "keywords": [
    "video",
    "tiktok video",
    "instagram video",
    "instagram reel",
    "video ad",
    "vertical ad",
    "launch video",
    "motion",
    "reel",
    "short",
    "animation"
   ],
   "skill": "product-launch-motion",
   "output": "assets/<campaign>/"
  },
  {
   "desk": "Leads",
   "keywords": [
    "leads",
    "lead",
    "suppress",
    "opt out",
    "prospect",
    "prospects",
    "prospecting"
   ],
   "skill": "prospecting",
   "output": "leads/<date>.md"
  },
  {
   "desk": "Cold email",
   "keywords": [
    "outreach",
    "cold email",
    "email",
    "emails",
    "follow up",
    "sequence"
   ],
   "skill": "cold-email",
   "output": "campaigns/<id>/outreach.md"
  },
  {
   "desk": "Site audits",
   "keywords": [
    "seo",
    "search console",
    "ranking",
    "rankings",
    "technical audit",
    "site audit",
    "audit the site",
    "audit my site",
    "audit the website",
    "audit my website",
    "website audit",
    "sitemap",
    "broken links",
    "indexing",
    "keywords"
   ],
   "skill": "seo-audit",
   "output": "reports/seo-<date>.md"
  },
  {
   "desk": "AI search",
   "keywords": [
    "geo",
    "aeo",
    "ai visibility",
    "llm visibility",
    "ai search",
    "citations"
   ],
   "skill": "ai-seo",
   "output": "reports/geo-<date>.md"
  },
  {
   "desk": "Landing pages",
   "keywords": [
    "cro",
    "conversion",
    "landing page",
    "signup",
    "funnel",
    "paywall",
    "pricing page"
   ],
   "skill": "cro",
   "output": "experiments/<date>-hypothesis.md"
  },
  {
   "desk": "Reports",
   "keywords": [
    "report",
    "analytics",
    "campaign results",
    "how many signups",
    "post results",
    "which hook",
    "metrics",
    "performance",
    "weekly",
    "traffic",
    "attribution"
   ],
   "skill": "marketing-reporting",
   "output": "reports/<date>.md"
  },
  {
   "desk": "Paid ads",
   "keywords": [
    "ads",
    "paid ads",
    "ad campaign",
    "advertising"
   ],
   "skill": "ads",
   "output": "none",
   "off": true
  }
 ],
 "rules": {
  "NUMERIC_CLAIM": "(\\d[\\d,.]*\\s?%|[$€£]\\s?\\d|\\b\\d[\\d,.]*\\+?\\s?(?:x\\b|users|customers|students|subscribers|reviews|schools|companies|downloads))",
  "OVERCLAIM": "(?<!\\w)(guarantee[ds]?|risk[- ]free|go viral|#\\s?1\\b|no\\.\\s?1\\b|number one\\b|top[- ]rated|best[- ](?:in|ever|selling)\\b|the best\\b|proven to|scientifically proven|everyone (?:loves|uses))",
  "LABEL": "\\[(hypothesis|estimated|proposal|owner|gap|budget)\\]"
 }
};

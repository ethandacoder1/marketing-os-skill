// Made by tools/site.py from config/routing.json and mos/claims.py. Do not edit.
window.MOS = {
 "desks": [
  "What to fix first",
  "Ideas",
  "Brand and audience",
  "Research",
  "Social posts",
  "Writing",
  "Communities",
  "Partners and creators",
  "Press and events",
  "Launches",
  "Demo videos",
  "Video ads",
  "Leads",
  "Cold email",
  "Email lists",
  "Google and app stores",
  "AI search",
  "Landing pages",
  "Prices and offers",
  "Reports",
  "Paid ads"
 ],
 "routes": [
  {
   "desk": 0,
   "keywords": [
    "market",
    "diagnose",
    "what next",
    "bottleneck",
    "this week",
    "fix first",
    "do first",
    "focus on",
    "start with",
    "priority",
    "why is nobody",
    "nobody buys",
    "no sales",
    "no customers",
    "not growing",
    "stuck",
    "holding me back",
    "what should i do"
   ],
   "skill": "startup-diagnosis",
   "output": "campaigns/<date>-diagnosis.md"
  },
  {
   "desk": 0,
   "keywords": [
    "strategy",
    "marketing plan",
    "go to market",
    "gtm",
    "plan",
    "roadmap",
    "quarter plan",
    "90 day",
    "30 day",
    "first 30 days",
    "prioritize"
   ],
   "skill": "marketing-plan",
   "output": "campaigns/<date>-plan.md"
  },
  {
   "desk": 1,
   "keywords": [
    "ideas",
    "idea",
    "brainstorm",
    "ways to grow",
    "growth tactics",
    "get more users",
    "get more customers",
    "more customers",
    "first customers",
    "first users",
    "get the word out",
    "with no money",
    "no budget",
    "promote",
    "promotion"
   ],
   "skill": "marketing-ideas",
   "output": "campaigns/<date>-ideas.md"
  },
  {
   "desk": 2,
   "keywords": [
    "context",
    "positioning",
    "icp",
    "brand voice",
    "profile",
    "who is my customer",
    "target audience",
    "messaging",
    "value proposition"
   ],
   "skill": "product-marketing",
   "output": "context.md draft"
  },
  {
   "desk": 3,
   "keywords": [
    "research",
    "customers",
    "audience",
    "market intelligence",
    "what customers say",
    "reviews say",
    "survey",
    "interview",
    "interviews",
    "persona"
   ],
   "skill": "customer-research",
   "output": "research/<date>-<topic>.md"
  },
  {
   "desk": 3,
   "keywords": [
    "market size",
    "how big is the market",
    "demand",
    "would anyone buy",
    "is there a market",
    "validate",
    "validate my idea"
   ],
   "skill": "market-research",
   "output": "research/<date>-<topic>.md"
  },
  {
   "desk": 3,
   "keywords": [
    "competitor",
    "competitors",
    "rival",
    "rivals",
    "competition",
    "what are they charging",
    "compare us"
   ],
   "skill": "competitor-profiling",
   "output": "research/<date>-<topic>.md"
  },
  {
   "desk": 17,
   "keywords": [
    "alternative page",
    "alternatives page",
    "versus page",
    "vs page",
    "comparison page",
    "compare page",
    "alternative to"
   ],
   "skill": "competitors",
   "output": "campaigns/<id>/page.md"
  },
  {
   "desk": 3,
   "keywords": [
    "how did they grow",
    "how they grew",
    "reverse engineer",
    "teardown",
    "copy their marketing",
    "growth story"
   ],
   "skill": "reverse-engineer-marketing",
   "output": "research/<date>-<topic>.md"
  },
  {
   "desk": 0,
   "keywords": [
    "second opinion",
    "council",
    "what would seth godin",
    "what would ogilvy",
    "different opinions",
    "board of advisors",
    "debate"
   ],
   "skill": "marketing-council",
   "output": "campaigns/<date>-<topic>.md"
  },
  {
   "desk": 0,
   "keywords": [
    "psychology",
    "why do people buy",
    "why people buy",
    "persuasion",
    "bias",
    "biases",
    "behavioral"
   ],
   "skill": "marketing-psychology",
   "output": "campaigns/<date>-<topic>.md"
  },
  {
   "desk": 4,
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
    "threads",
    "bluesky",
    "facebook",
    "tweet",
    "tweets",
    "x thread",
    "carousel",
    "calendar",
    "content",
    "what to post",
    "week of posts"
   ],
   "skill": "social",
   "output": "campaigns/<id>/posts.json"
  },
  {
   "desk": 5,
   "keywords": [
    "content strategy",
    "content plan",
    "blog",
    "blog post",
    "article",
    "articles",
    "newsletter topics",
    "what to write about",
    "topics",
    "editorial"
   ],
   "skill": "content-strategy",
   "output": "campaigns/<id>/content.md"
  },
  {
   "desk": 5,
   "keywords": [
    "copy",
    "copywriting",
    "headline",
    "headlines",
    "tagline",
    "slogan",
    "homepage",
    "write my website",
    "about page",
    "product description",
    "product descriptions",
    "rewrite my page",
    "sales page",
    "landing page copy",
    "flyer",
    "poster text",
    "menu text"
   ],
   "skill": "copywriting",
   "output": "campaigns/<id>/copy.md"
  },
  {
   "desk": 5,
   "keywords": [
    "edit",
    "proofread",
    "tighten",
    "shorten",
    "polish",
    "improve this text",
    "make this sound better",
    "rewrite this",
    "grammar",
    "too long",
    "sounds like ai",
    "sound human"
   ],
   "skill": "copy-editing",
   "output": "campaigns/<id>/copy.md"
  },
  {
   "desk": 6,
   "keywords": [
    "organic",
    "community",
    "communities",
    "reddit",
    "discord",
    "forum",
    "forums",
    "facebook group",
    "slack group",
    "join groups"
   ],
   "skill": "community-marketing",
   "output": "campaigns/<id>/opportunities.md"
  },
  {
   "desk": 6,
   "keywords": [
    "directory",
    "directories",
    "list my app",
    "get listed",
    "listing sites",
    "submit my",
    "where to list"
   ],
   "skill": "directory-submissions",
   "output": "campaigns/<id>/opportunities.md"
  },
  {
   "desk": 7,
   "keywords": [
    "partnership",
    "partnerships",
    "partner",
    "partner with",
    "collab",
    "collaborate",
    "cross promote",
    "joint campaign",
    "joint webinar"
   ],
   "skill": "co-marketing",
   "output": "campaigns/<id>/partners.md"
  },
  {
   "desk": 7,
   "keywords": [
    "influencer",
    "influencers",
    "creator",
    "creators",
    "ambassador",
    "ambassadors",
    "sponsor a youtuber",
    "sponsor",
    "ugc",
    "gifted",
    "streamer"
   ],
   "skill": "influencer-marketing",
   "output": "campaigns/<id>/creators.md"
  },
  {
   "desk": 8,
   "keywords": [
    "press",
    "press release",
    "journalist",
    "journalists",
    "reporter",
    "news",
    "newspaper",
    "media coverage",
    "pr",
    "podcast",
    "podcasts",
    "get featured",
    "bad review crisis",
    "crisis"
   ],
   "skill": "public-relations",
   "output": "campaigns/<id>/press.md"
  },
  {
   "desk": 8,
   "keywords": [
    "event",
    "events",
    "webinar",
    "webinars",
    "meetup",
    "conference",
    "booth",
    "trade show",
    "workshop",
    "open day",
    "fair",
    "sell tickets",
    "tickets",
    "attendees",
    "show up"
   ],
   "skill": "events",
   "output": "campaigns/<id>/event.md"
  },
  {
   "desk": 9,
   "keywords": [
    "launch",
    "launching",
    "launch plan",
    "product hunt",
    "waitlist",
    "beta",
    "early access",
    "grand opening",
    "opening",
    "new feature announcement",
    "announce",
    "release"
   ],
   "skill": "launch",
   "output": "campaigns/<id>/launch.md"
  },
  {
   "desk": 10,
   "keywords": [
    "demo video",
    "video mode demo",
    "demo",
    "walkthrough",
    "screencast",
    "screen recording",
    "show how it works"
   ],
   "skill": "demo-video",
   "output": "assets/<campaign>/"
  },
  {
   "desk": 11,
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
    "reels",
    "short",
    "shorts",
    "animation",
    "trailer",
    "promo clip"
   ],
   "skill": "product-launch-motion",
   "output": "assets/<campaign>/"
  },
  {
   "desk": 11,
   "keywords": [
    "which video",
    "video tools",
    "ai avatar",
    "ai video",
    "video series",
    "video ideas",
    "make videos repeatable"
   ],
   "skill": "video",
   "output": "campaigns/<id>/video-plan.md"
  },
  {
   "desk": 11,
   "keywords": [
    "image",
    "images",
    "graphic",
    "graphics",
    "picture",
    "pictures",
    "photo",
    "photos",
    "banner image",
    "thumbnail",
    "blog hero",
    "illustration",
    "infographic",
    "logo"
   ],
   "skill": "image",
   "output": "assets/<campaign>/"
  },
  {
   "desk": 12,
   "keywords": [
    "leads",
    "lead",
    "lead list",
    "suppress",
    "opt out",
    "prospect",
    "prospects",
    "prospecting",
    "find clients",
    "find companies",
    "who to contact",
    "who to pitch",
    "potential customers"
   ],
   "skill": "prospecting",
   "output": "leads/<date>.md"
  },
  {
   "desk": 13,
   "keywords": [
    "outreach",
    "cold email",
    "cold emails",
    "cold outreach",
    "cold message",
    "pitch email",
    "follow up",
    "nobody replies",
    "reach out"
   ],
   "skill": "cold-email",
   "output": "campaigns/<id>/outreach.md"
  },
  {
   "desk": 12,
   "keywords": [
    "sales deck",
    "pitch deck",
    "one pager",
    "objection",
    "objections",
    "sales script",
    "demo script",
    "proposal",
    "too expensive",
    "case study"
   ],
   "skill": "sales-enablement",
   "output": "campaigns/<id>/sales.md"
  },
  {
   "desk": 12,
   "keywords": [
    "revops",
    "lead scoring",
    "lifecycle stage",
    "mql",
    "sql leads",
    "crm",
    "pipeline stages",
    "sales and marketing"
   ],
   "skill": "revops",
   "output": "campaigns/<id>/revops.md"
  },
  {
   "desk": 14,
   "keywords": [
    "email",
    "emails",
    "newsletter",
    "welcome email",
    "welcome emails",
    "sequence",
    "email sequence",
    "drip",
    "nurture",
    "win back",
    "mailing list",
    "abandoned cart email",
    "onboarding emails"
   ],
   "skill": "emails",
   "output": "campaigns/<id>/emails.md"
  },
  {
   "desk": 14,
   "keywords": [
    "sms",
    "text message",
    "text messages",
    "texting",
    "whatsapp",
    "mms"
   ],
   "skill": "sms",
   "output": "campaigns/<id>/sms.md"
  },
  {
   "desk": 14,
   "keywords": [
    "lead magnet",
    "freebie",
    "ebook",
    "checklist",
    "template to give away",
    "give away",
    "grow my email list",
    "email list",
    "collect emails",
    "free guide",
    "free download"
   ],
   "skill": "lead-magnets",
   "output": "campaigns/<id>/lead-magnet.md"
  },
  {
   "desk": 14,
   "keywords": [
    "free tool",
    "free tools",
    "calculator",
    "quiz",
    "grader",
    "generator as marketing"
   ],
   "skill": "free-tools",
   "output": "campaigns/<id>/free-tool.md"
  },
  {
   "desk": 15,
   "keywords": [
    "seo",
    "google",
    "search console",
    "ranking",
    "rankings",
    "rank",
    "technical audit",
    "site audit",
    "audit the site",
    "audit my site",
    "audit the website",
    "audit my website",
    "audit my page",
    "website audit",
    "sitemap",
    "broken links",
    "indexing",
    "indexed",
    "keywords",
    "traffic dropped",
    "not showing up",
    "find my site"
   ],
   "skill": "seo-audit",
   "output": "reports/seo-<date>.md"
  },
  {
   "desk": 16,
   "keywords": [
    "geo",
    "aeo",
    "ai visibility",
    "llm visibility",
    "ai search",
    "citations",
    "chatgpt",
    "perplexity",
    "ai overviews",
    "ai answers",
    "gemini"
   ],
   "skill": "ai-seo",
   "output": "reports/geo-<date>.md"
  },
  {
   "desk": 15,
   "keywords": [
    "schema",
    "schema markup",
    "structured data",
    "json ld",
    "rich results",
    "rich snippets",
    "star ratings in google"
   ],
   "skill": "schema",
   "output": "reports/schema-<date>.md"
  },
  {
   "desk": 15,
   "keywords": [
    "site structure",
    "navigation",
    "site map plan",
    "which pages",
    "what pages",
    "url structure",
    "restructure",
    "menu structure",
    "internal links"
   ],
   "skill": "site-architecture",
   "output": "reports/structure-<date>.md"
  },
  {
   "desk": 15,
   "keywords": [
    "programmatic",
    "programmatic seo",
    "hundreds of pages",
    "page for every city",
    "pages for every",
    "location pages",
    "city pages",
    "template pages"
   ],
   "skill": "programmatic-seo",
   "output": "reports/pages-<date>.md"
  },
  {
   "desk": 15,
   "keywords": [
    "backlink",
    "backlinks",
    "link building",
    "links to my site",
    "sites to link",
    "guest post",
    "guest posts",
    "domain authority"
   ],
   "skill": "link-building",
   "output": "campaigns/<id>/links.md"
  },
  {
   "desk": 15,
   "keywords": [
    "app store",
    "play store",
    "google play",
    "app listing",
    "app store listing",
    "app title",
    "app screenshots",
    "downloads",
    "aso",
    "app ranking"
   ],
   "skill": "aso",
   "output": "campaigns/<id>/store-listing.md"
  },
  {
   "desk": 17,
   "keywords": [
    "cro",
    "conversion",
    "conversions",
    "conversion rate",
    "landing page",
    "landing pages",
    "funnel",
    "visitors but",
    "people leave",
    "leave without",
    "bounce",
    "nobody signs up",
    "nobody clicks",
    "button"
   ],
   "skill": "cro",
   "output": "experiments/<date>-hypothesis.md"
  },
  {
   "desk": 17,
   "keywords": [
    "signup",
    "sign up",
    "sign up form",
    "signup form",
    "registration",
    "register",
    "trial start",
    "create account",
    "form fields"
   ],
   "skill": "signup",
   "output": "experiments/<date>-hypothesis.md"
  },
  {
   "desk": 17,
   "keywords": [
    "onboarding",
    "activation",
    "activate",
    "first session",
    "first run",
    "new users leave",
    "never come back",
    "stop using",
    "aha moment",
    "tutorial"
   ],
   "skill": "onboarding",
   "output": "experiments/<date>-hypothesis.md"
  },
  {
   "desk": 17,
   "keywords": [
    "paywall",
    "paywalls",
    "upgrade screen",
    "upgrade prompt",
    "free to paid",
    "ask users to pay",
    "upsell"
   ],
   "skill": "paywalls",
   "output": "experiments/<date>-hypothesis.md"
  },
  {
   "desk": 17,
   "keywords": [
    "popup",
    "popups",
    "pop up",
    "modal",
    "exit intent",
    "sticky bar",
    "banner"
   ],
   "skill": "popups",
   "output": "experiments/<date>-hypothesis.md"
  },
  {
   "desk": 18,
   "keywords": [
    "pricing",
    "price",
    "prices",
    "charge",
    "how much should",
    "raise prices",
    "pricing page",
    "tiers",
    "discount",
    "subscription price",
    "freemium"
   ],
   "skill": "pricing",
   "output": "campaigns/<date>-<topic>.md"
  },
  {
   "desk": 18,
   "keywords": [
    "offer",
    "offers",
    "bundle",
    "bundles",
    "bonus",
    "deal",
    "gift card",
    "guarantee",
    "special",
    "sale",
    "black friday",
    "christmas",
    "holiday"
   ],
   "skill": "offers",
   "output": "campaigns/<date>-<topic>.md"
  },
  {
   "desk": 18,
   "keywords": [
    "churn",
    "cancel",
    "cancels",
    "canceling",
    "cancellation",
    "retention",
    "keep customers",
    "losing customers",
    "failed payments",
    "dunning",
    "refund"
   ],
   "skill": "churn-prevention",
   "output": "campaigns/<date>-<topic>.md"
  },
  {
   "desk": 7,
   "keywords": [
    "referral",
    "referrals",
    "refer a friend",
    "word of mouth",
    "affiliate",
    "affiliates",
    "loyalty",
    "invite friends",
    "reward customers"
   ],
   "skill": "referrals",
   "output": "campaigns/<date>-<topic>.md"
  },
  {
   "desk": 17,
   "keywords": [
    "ab test",
    "a b test",
    "split test",
    "test two",
    "fair test",
    "plan a fair test",
    "plan a test",
    "experiment",
    "which version",
    "significant",
    "sample size"
   ],
   "skill": "ab-testing",
   "output": "experiments/<date>-hypothesis.md"
  },
  {
   "desk": 19,
   "keywords": [
    "report",
    "campaign results",
    "how many signups",
    "post results",
    "which hook",
    "metrics",
    "performance",
    "weekly",
    "traffic",
    "how are we doing",
    "how did",
    "what worked",
    "results",
    "numbers"
   ],
   "skill": "marketing-reporting",
   "output": "reports/<date>.md"
  },
  {
   "desk": 19,
   "keywords": [
    "analytics",
    "google analytics",
    "ga4",
    "gtm",
    "tag manager",
    "tracking plan",
    "what to track",
    "event names",
    "utm",
    "utms",
    "mixpanel",
    "posthog"
   ],
   "skill": "analytics",
   "output": "reports/tracking-<date>.md"
  },
  {
   "desk": 19,
   "keywords": [
    "conversion tracking",
    "pixel",
    "meta pixel",
    "conversions api",
    "track purchases",
    "track signups",
    "double counted",
    "missing conversions"
   ],
   "skill": "conversion-tracking",
   "output": "reports/tracking-<date>.md"
  },
  {
   "desk": 19,
   "keywords": [
    "attribution",
    "which channel",
    "where do customers come from",
    "where my customers come from",
    "where signups come from",
    "which marketing works",
    "credit for"
   ],
   "skill": "attribution",
   "output": "reports/<date>.md"
  },
  {
   "desk": 19,
   "keywords": [
    "every week",
    "every day",
    "recurring",
    "routine",
    "automate",
    "autopilot",
    "on a schedule",
    "weekly habit",
    "loop"
   ],
   "skill": "marketing-loops",
   "output": "campaigns/<date>-loop.md"
  },
  {
   "desk": 20,
   "keywords": [
    "ads",
    "ad",
    "paid ads",
    "ad campaign",
    "advertising",
    "google ads",
    "facebook ads",
    "meta ads",
    "tiktok ads",
    "boost a post",
    "ad budget"
   ],
   "skill": "ads",
   "output": "none",
   "off": true
  }
 ],
 "rules": [
  {
   "kind": "number",
   "why": "numeric claim without evidence or a label",
   "rx": "\\bper ?cent of\\b|\\b(?:\\d[\\d.]*|\\w+) per ?cent\\b|\\d[\\d,.]*\\s?%(?! (?:rye|wholemeal|wholewheat|cotton|wool|linen|silk|leather|beef|arabica|beeswax|cocoa|cacao)\\b)|[$€£]\\s?\\d|\\b\\d[\\d,.]*\\+?\\s?x (?:\\w+er\\b|more|your|the|growth|roi|returns?|revenue|sales|results?|engagement|conversions?)|\\b\\d[\\d,.]*\\+?\\s?(?:users|customers|students|subscribers|reviews|schools|companies|downloads)",
   "i": true
  },
  {
   "kind": "crowd",
   "why": "numeric claim about people without evidence",
   "rx": "\\b(?:\\d{1,3}(?:,\\d{3})+\\+?|\\d{3,}\\+?|\\d+\\+|\\d[\\d.]*\\s?[km]\\b\\+?|\\d[\\d.]*\\s(?:thousand|million|billion)|(?:tens of |hundreds of )?thousands of|(?:half a |a |one |two |ten )(?:hundred|thousand|million|billion)|(?:hundreds|millions|billions|dozens) of) (?:\\w+ ){0,2}(?:users?|customers?|clients?|students?|teachers?|subscribers?|members?|fans|followers|bakers|teams?|people|parents|families|creators|founders|developers|reviews?|schools?|companies|businesses|brands|downloads?|installs?|orders|homeowners|shoppers|locals)\\b|\\b(?:trusted|loved|adored|preferred|chosen) by\\b|\\bused by (?:over |more than )?(?:\\d{1,3}(?:,\\d{3})+\\+?|\\d{3,}\\+?|\\d+\\+|\\d[\\d.]*\\s?[km]\\b\\+?|\\d[\\d.]*\\s(?:thousand|million|billion)|(?:tens of |hundreds of )?thousands of|(?:half a |a |one |two |ten )(?:hundred|thousand|million|billion)|(?:hundreds|millions|billions|dozens) of)|\\bjoin (?:over |more than |the )?(?:\\d{1,3}(?:,\\d{3})+\\+?|\\d{3,}\\+?|\\d+\\+|\\d[\\d.]*\\s?[km]\\b\\+?|\\d[\\d.]*\\s(?:thousand|million|billion)|(?:tens of |hundreds of )?thousands of|(?:half a |a |one |two |ten )(?:hundred|thousand|million|billion)|(?:hundreds|millions|billions|dozens) of)|\\b(?:helped|served|taught|saved|sold|shipped|delivered) (?:over |more than )?(?:(?:\\d{1,3}(?:,\\d{3})+\\+?|\\d{3,}\\+?|\\d+\\+|\\d[\\d.]*\\s?[km]\\b\\+?|\\d[\\d.]*\\s(?:thousand|million|billion)|(?:tens of |hundreds of )?thousands of|(?:half a |a |one |two |ten )(?:hundred|thousand|million|billion)|(?:hundreds|millions|billions|dozens) of)|thousands|millions|hundreds)\\b|\\bmore \\w+ (?:choose|use|trust|prefer|pick)\\b|\\b(?:everyone|everybody) (?:in|at|from|is|we)\\b|\\bevery (?:single )?one of our\\b|\\beveryone(?:['’]s)? (?:loves|uses|switching|talking)\\b|\\b[0-5]\\.\\d\\s?(?:/\\s?5|out of 5|stars?\\b)|\\b5\\s?(?:/\\s?5\\b|out of 5|stars\\b)|\\b(?:five|5)-star\\b|\\b(?:\\d+|nine|eight|four|three) (?:out of|in) (?:every )?(?:\\d+|ten|five|four) (?:\\w+ ){0,3}(?:recommend|agree|prefer|choose|say|would|love|see|report|switch|trust)",
   "i": true
  },
  {
   "kind": "speed",
   "why": "numeric claim about results without evidence",
   "rx": "\\b(?:\\d+|two|three|four|five|ten) times (?:faster|cheaper|better|more|as|longer|stronger)\\b|\\btwice (?:as|the)\\b|\\bsav(?:e|es|ing|ed) (?:you )?(?:up to )?\\d+\\+? (?:hours?|minutes?|days?)\\b|\\b(?:by|up to|lose|gain|drop|add) (?:up to |over |an average of )?\\d+ (?:points?|pounds?|lbs?|kilos?|kg|grades?|places|positions)\\b|\\b(?:learn|master|speak|lose|gain|earn|grow|heal|transform|fluent(?:ly)?|results?)\\b[^.!?\\n]{0,40}\\bin (?:(?:just|only|under|less than|as little as) (?:\\d+|\\w+) (?:minutes?|hours?|days?|weeks?|months?)|(?:\\d+|\\w+) (?:days?|weeks?))\\b|\\b(?:sells?|sold|finds? you|hired|approved|visible|pain[- ]free|debt[- ]free) (?:\\w+ ){0,2}(?:in|within) (?:\\w+ )?(?:\\d+|\\w+) (?:hours?|days?|weeks?|months?)\\b|\\brise \\d+ points\\b|\\b(?:six|seven)[- ]figures?\\b|\\bin (?:just|only|under|as little as) (?:\\d+|one|two|three|four|five|six|seven|ten) (?:sessions?|lessons?|visits?|treatments?|uses|days|weeks)\\b|\\b(?:job|soulmate|body|body fat|fit|customers|clients|followers|sales|career) (?:in|within) (?:just )?(?:\\d+|\\w+) (?:days|weeks)\\b|\\bregrow\\w*\\b|\\badds? (?:years|inches|pounds)\\b",
   "i": true
  },
  {
   "kind": "boast",
   "why": "unsupported superlative or guarantee",
   "rx": "#\\s?1\\b|\\bno\\.\\s?1\\b|\\bnumber one\\b|\\btop[- ]rated\\b|\\baward[- ]winning\\b|\\b(?:world|industry|market)(?:['’]s)?[- ](?:leading|best|first|class)\\b|\\bleading \\w+ (?:in|for)\\b|\\bbest[- ](?:in|ever|selling)\\b|\\bthe best\\b(?! (?:parts?|bits?|time|way|day)\\b)|\\bbest (?!served|enjoyed|eaten|kept|stored|used|before)(?:\\w+ ){1,2}in \\w+|\\bunrival+ed\\b|\\bunbeatable\\b|\\bunmatched\\b|\\bsecond to none\\b|\\bhands down\\b|\\b(?:the|\\w+['’]s) (?!(?:latest|rest|west|test|guest|forest|harvest|contest|request|nearest|closest|interest|chest|nest|vest|quest|protest|suggest|invest|digest|honest|modest|midwest|northwest|southwest|earliest|youngest)\\b)\\w{3,}est (?:\\w+[ -]){1,3}?(?:in|on|of|around|ever|anywhere|you|money|period|for miles)\\b|\\b(?!today|let|it|that|here|there|what)\\w+['’]s (?!(?:latest|rest|west|test|guest|forest|harvest|contest|request|nearest|closest|interest|chest|nest|vest|quest|protest|suggest|invest|digest|honest|modest|midwest|northwest|southwest|earliest|youngest)\\b)(?:\\w{3,}est|most \\w+|favou?rite|only)\\b|\\bmost[- ](?:downloaded|loved|trusted|popular|advanced|accurate|reliable|affordable|effective|powerful|awarded|recommended|reviewed)\\b|\\bthe (?:world['’]s )?most (?!of\\b|people\\b|common\\b|recent\\b|out\\b)\\w+ \\w+\\b|\\bno other \\w+\\b|\\bthe only \\w+ (?:that|you|to)\\b|\\b(?:the )?future of \\w+\\b|\\bbar none\\b|\\bby far\\b|\\bnothing (?:else )?(?:comes close|compares)\\b|\\b(?:\\w+er|better|more \\w+|less) than (?:any|every|all|other|the competition|the others|most|your current|anyone|anything)\\b|\\blasts? longer\\b|\\bcosts? less\\b|\\b(?:unbreakable|unhackable|unmissable|indestructible|unstoppable|flawless|incomparable|unparalleled|legendary|world[- ]famous)\\b",
   "i": true
  },
  {
   "kind": "promise",
   "why": "unsupported superlative or guarantee",
   "rx": "\\bguarantee[ds]?\\b|\\brisk[- ]free\\b|\\bgo viral\\b|\\b(?:double|triple|quadruple|10x|skyrocket) your\\b|\\bnever (?:fail|lose|worry|forget)\\b|\\bnever (?:[\\w']+ ){1,5}again\\b|\\byou(?:['’]ll| will) (?:definitely |always |never )?(?:rank|earn|pass|win|lose|get into|make [$€£]?\\d)|\\b(?:always|never) (?:works|fails|breaks|crashes|lets you down)\\b|\\b(?:fail[- ]?proof|foolproof|zero risk|no[- ]risk|pays? for itself|cannot fail|can['’]t fail)\\b|\\bpromised?\\b(?= *[.!]|$)|\\bno exceptions\\b|\\b(?:every|each) time, |\\bpass \\w+(?: \\w+){0,3} (?:the )?first time\\b|\\b(?:fix|solve|cure|remove|beat) any \\w+\\b|\\bor your money back\\b|\\bwhile you sleep\\b|\\bno (?:diet|dieting|exercise|effort|experience|skill|willpower|work) (?:needed|required|necessary)\\b|\\b(?:rich|famous|success|results?|score|sales|followers)\\b[^.!?\\n]{0,30}\\bovernight\\b|\\bor we(?:['’]ll)? pay\\b|\\b(?:first|1st) try\\b|\\bevery single (?:time|\\w+er|customer|client|student|user)\\b|\\bsecret (?:method|formula|trick|system)\\b|\\bget rich\\b|\\bquit your (?:day )?job\\b|\\b(?:every|all) (?:student|customer|client|patient|graduate)s? (?:\\w+ )?(?:pass|get|see|land|lose|earn|win)\\w*\\b",
   "i": true
  },
  {
   "kind": "health",
   "why": "health or science claim without proof",
   "rx": "\\bproven to\\b|\\b(?:clinically|scientifically|medically|lab)[- ](?:proven|tested|backed|approved)\\b|\\bbacked by (?:science|research|studies)\\b|\\bstudies (?:show|prove)\\b|\\b(?:doctor|dentist|dermatologist|vet|expert|pediatrician)[- ](?:recommended|approved|backed)\\b|\\b(?:cur|heal|treat|prevent|boost|burn|melt|revers|reduc|reliev|eliminat|lower|strengthen|banish|fight|eras|detoxif|improv|restor|end|stop)(?:s|es|ing|e|ies|y)? (?:[\\w'’]+ ){0,3}(?:immun\\w+|metaboli\\w+|gut|digestion|fat|weight|blood (?:pressure|sugar)|cholesterol|inflammation|wrinkles|ag(?:e?ing)|acne|anxiety|cancer|depression|diabetes|eczema|insomnia|pain|adhd|migraines?|arthritis|stress|toxins?|testosterone|hair loss|memory|focus|flu|colds?)\\b|\\bdetox\\w*\\b|\\bimmunity\\b|\\bcures? \\w+|\\bkills? (?:\\d[\\d.]*|\\w+) ?(?:%|per ?cent) of\\b|\\bvisibl[ey] (?:younger|\\w+ reduction|results)\\b|\\bmiracle\\b|\\bFDA[- ]approved\\b|\\b(?:chemical|toxin|side[- ]effect)[- ]free\\b|\\b(?:no|zero|without) side effects\\b|\\b(?:100%|completely|totally|perfectly) safe\\b",
   "i": true
  },
  {
   "kind": "scarcity",
   "why": "urgency or scarcity without proof",
   "rx": "\\bonly (?:\\d+|a few|a handful|two|three|four|five) (?:\\w+ )?(?:left|remaining|spots?|seats?|places|slots?)\\b|\\b(?:just|last) (?:\\d+|a few|two|three) (?:\\w+ )?(?:left|remaining|spots?|seats?|slots?)\\b|\\b(?:offer|sale|deal|price|discount) ends\\b|\\bends (?:tonight|today|soon|tomorrow|at midnight)\\b|\\blast chance\\b|\\bdemand is (?:so|very|really)\\b|\\bonly \\w+ (?:of these|of them|exist|were made|will be made)\\b|\\bselling (?:out|fast)\\b|\\blimited[- ]time\\b|\\bprices? (?:are |is )?(?:going|go|goes) up\\b|\\bact (?:now|fast)\\b|\\bhurry\\b|\\bbefore (?:it['’]s|they['’]re) (?:gone|too late)\\b|\\b(?:almost|nearly) (?:gone|sold out|full)\\b|\\btoday only\\b|\\bdon['’]t miss out\\b|\\bwhile (?:supplies|stocks?) lasts?\\b",
   "i": true
  },
  {
   "kind": "endorsement",
   "why": "endorsement without proof",
   "rx": "\\bas (?:seen|featured|heard) (?:on|in|at)\\b|\\bfeatured (?:on|in|by)\\b|(?<!not )(?<!made or )\\b(?:recommended|endorsed|approved|used) by (?!you\\b)(?:\\w+ ){0,2}(?:every(?:one|body)|people|owners|students|clients|users|neighbou?rs|doctors?|dentists?|dermatologists?|experts?|scientists?|nurses?|vets?|trainers?|therapists?|chefs?|mechanics?|teachers?|parents?|mums?|moms?|professionals?|pros|celebrities|locals|critics|customers|investors)\\b|(?<!not )(?<!made or )\\b(?:recommended|endorsed|approved) by\\b|\\b(?:every(?:one|body)|people|owners|students|clients|users|neighbou?rs|doctors?|dentists?|dermatologists?|experts?|scientists?|nurses?|vets?|trainers?|therapists?|chefs?|mechanics?|teachers?|parents?|mums?|moms?|professionals?|pros|celebrities|locals|critics|customers|investors) (?:[\\w-]+ ){0,3}?(?:trusts?|swears? by|recommends?|agrees?|prefers?|raves?|says? (?:our|we|it|this)|already (?:wear|us|own|switch|lov)\\w*|(?:actually )?(?:use|choose|pick) themselves|can['’]t (?:get enough|stop|believe)|loves? (?:it|this|us|our)|(?:do not|don['’]t|won['’]t|hate)(?: \\w+)? (?:want|tell|this))\\b",
   "i": true
  },
  {
   "kind": "endorsement",
   "why": "a quoted person without proof",
   "rx": "[\\\"“][^\\\"“”]{4,}[\\\"”]\\s*(?:[-–—,]+\\s*[A-Z][a-z]+|,?\\s*(?:-|–|—)?\\s*(?:says?|said|raves?|writes?|according to)\\b)",
   "i": false
  }
 ],
 "label": "\\[(hypothesis|estimated|proposal|owner|gap|budget)\\]"
};

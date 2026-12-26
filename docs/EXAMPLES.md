# Examples

Made-up businesses, real output, unedited. "Plain Claude" got the same request and the same facts. These come from the [blind comparison](COMPARISON.md),
where every full text is linked, including the one where a judge liked plain Claude's writing more.

## A food walk in Osaka

> *"Write 6 Instagram posts to get bookings for my food walk for the spring season."*

Hiroshi is a retired train engineer. He mentioned that cherry blossom season is already 60% booked, and May and June are almost empty.
Plain Claude spent a whole post on cherry blossom season. The skill noticed where the help was needed:

> Cherry blossom season is late March to early April. Those evenings are filling up, so I would like to tell you about May and June instead.
>
> In May the evenings are long and mild, good for walking from one counter to the next. June is the rainy season in Osaka, so bring an umbrella. The food does
> not mind the rain.

And the last post ends:

> I will not be late. I drove trains for 38 years.

One judge marked that line as made up, because Hiroshi never promised to be on time. Fair. [All six posts](../evals/results/food-walks-skill.md)

## A dog groomer in Melbourne

> *"Can you write me a Google Business post for January? Something that gets people booking."*

| Plain Claude | The skill |
| --- | --- |
| "...the van's aircon is running icy cold" | "And the van's cool again." |
| "One dog at a time, no cages, no waiting around." | "Dogs only (sorry, cats) and no biters. I'm not being funny, there's one of me and one pair of hands." |

Kylie never said "icy cold" or "no cages". Customers would hold her to both. The skill opened with *"Back from the coast with a dog who smells like the coast?"*
and also wrote her a reply to the one-star review she had mentioned. [Both versions](../evals/results/)

## A bike co-op in Minneapolis

> *"We need an 'About us' page for our new website."*

Plain Claude:

> We believe a working bike is freedom: getting to work, to school, to the lake, to a friend's house, on your own terms.

The skill:

> You bring the bike that's been making that noise since August. We have the tools, and a volunteer who will work through it with you. You leave knowing how a
> brake works, and that's the point.

It was shorter, and the judges counted about one made-up detail against twelve. [Both versions](../evals/results/)

## What a refusal looks like

```
> check bakery "Trusted by 5,000 people. The best sourdough in town."

line 1: numeric claim about people without evidence: 'Trusted by'
line 1: unsupported superlative or guarantee: 'The best'
```

If the bakery really has counted 5,000 customers, the claim can be used once it points at its proof:

```
> claim-add bakery "5,000 customers" ev-9e2efaf46c "We have served 5,000 customers"

{"claim": "c-6b34c3a2", "text": "5,000 customers", "rests_on": "the owner's word"}
```

The quote has to be in the saved source, word for word. If that source changes or gets too old, the claim stops working.

## A video

[`examples/hello-ad`](../examples) is an eight-second bakery ad drawn by code, with its posting kit. [How to render it](VIDEO.md)

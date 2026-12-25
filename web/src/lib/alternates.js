/**
 * Pair each post/episode with the path of its other-language version, or null when there is none
 * (not translated, or not published in that language). Base.astro then sends the PT/EN switch to
 * the other language's home and emits no hreflang, instead of pointing at a page that 404s.
 */
export function withAlternates(items, others, otherBasePath) {
  const translated = new Set(others.map((o) => o.topic_id));
  return items.map((item) => ({
    item,
    alt: translated.has(item.topic_id) ? `${otherBasePath}/${item.topic_id}` : null,
  }));
}

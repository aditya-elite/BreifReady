/** Scroll an element into view, without animation for users who prefer reduced motion. */
export function scrollToElement(element, block = "start") {
  const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  element?.scrollIntoView?.({ block, behavior: reduce ? "auto" : "smooth" });
}

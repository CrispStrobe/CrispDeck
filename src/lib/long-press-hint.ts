/**
 * Touch screens never show `title` tooltips, so icon-only buttons explain
 * themselves on a long press instead: hold a button, link or labelled control
 * for half a second and its title (or aria-label) appears above it. The tap
 * that ends a long press is swallowed, so reading a hint never triggers the
 * action. Mouse and pen input keep the browser's own tooltips.
 */
const HOLD_MS = 450;
const MOVE_TOLERANCE = 10;
const SELECTOR = 'button, a, summary, label, select, [role="button"], [title]';

function hintText(target: Element | null): { el: HTMLElement; text: string } | null {
  const el = target?.closest<HTMLElement>(SELECTOR);
  if (!el) return null;
  const text = (el.getAttribute('title') || el.getAttribute('aria-label') || '').trim();
  return text ? { el, text } : null;
}

export function installLongPressHints(doc: Document = document): () => void {
  let timer: ReturnType<typeof setTimeout> | undefined;
  let start: { x: number; y: number } | null = null;
  let bubble: HTMLDivElement | null = null;
  let swallowClick = false;

  const hide = () => { bubble?.remove(); bubble = null; };
  const cancel = () => { clearTimeout(timer); timer = undefined; start = null; };

  const show = (el: HTMLElement, text: string) => {
    hide();
    const rect = el.getBoundingClientRect();
    bubble = doc.createElement('div');
    bubble.className = 'long-press-hint';
    bubble.setAttribute('role', 'tooltip');
    bubble.textContent = text;
    doc.body.appendChild(bubble);
    const width = bubble.offsetWidth;
    const viewport = doc.documentElement.clientWidth;
    const left = Math.min(Math.max(8, rect.left + rect.width / 2 - width / 2), viewport - width - 8);
    const above = rect.top - bubble.offsetHeight - 8;
    bubble.style.left = `${left}px`;
    bubble.style.top = `${above > 8 ? above : rect.bottom + 8}px`;
    navigator.vibrate?.(10);
  };

  const onDown = (event: PointerEvent) => {
    if (event.pointerType !== 'touch') return;
    hide();
    const found = hintText(event.target as Element);
    if (!found) return;
    start = { x: event.clientX, y: event.clientY };
    timer = setTimeout(() => {
      timer = undefined;
      swallowClick = true;
      show(found.el, found.text);
    }, HOLD_MS);
  };
  const onMove = (event: PointerEvent) => {
    if (start && Math.hypot(event.clientX - start.x, event.clientY - start.y) > MOVE_TOLERANCE) cancel();
  };
  const onUp = () => {
    cancel();
    if (bubble) setTimeout(hide, 1200);
  };
  const onClick = (event: MouseEvent) => {
    if (!swallowClick) return;
    swallowClick = false;
    event.preventDefault();
    event.stopPropagation();
  };
  // iOS shows its own callout (copy link, select) on a long press.
  const onContextMenu = (event: Event) => { if (swallowClick || timer) event.preventDefault(); };
  const onScroll = () => { cancel(); hide(); };

  doc.addEventListener('pointerdown', onDown, true);
  doc.addEventListener('pointermove', onMove, true);
  doc.addEventListener('pointerup', onUp, true);
  doc.addEventListener('pointercancel', onScroll, true);
  doc.addEventListener('click', onClick, true);
  doc.addEventListener('contextmenu', onContextMenu, true);
  doc.addEventListener('scroll', onScroll, true);
  return () => {
    cancel(); hide();
    doc.removeEventListener('pointerdown', onDown, true);
    doc.removeEventListener('pointermove', onMove, true);
    doc.removeEventListener('pointerup', onUp, true);
    doc.removeEventListener('pointercancel', onScroll, true);
    doc.removeEventListener('click', onClick, true);
    doc.removeEventListener('contextmenu', onContextMenu, true);
    doc.removeEventListener('scroll', onScroll, true);
  };
}

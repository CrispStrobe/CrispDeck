import { describe, it, expect, vi, afterEach } from 'vitest';
import { installLongPressHints } from './long-press-hint';

function touch(type: string, target: Element, x = 10, y = 10) {
  const event = new MouseEvent(type, { bubbles: true, cancelable: true, clientX: x, clientY: y }) as MouseEvent & { pointerType: string };
  Object.defineProperty(event, 'pointerType', { value: 'touch' });
  target.dispatchEvent(event);
  return event;
}

describe('long-press hints', () => {
  let stop: (() => void) | undefined;
  afterEach(() => { stop?.(); document.body.innerHTML = ''; vi.useRealTimers(); });

  it('shows an icon button\'s label on a long press and swallows the tap that ends it', () => {
    vi.useFakeTimers();
    stop = installLongPressHints();
    const onclick = vi.fn();
    document.body.innerHTML = '<button aria-label="Schedule"><svg></svg></button>';
    const button = document.querySelector('button')!;
    button.addEventListener('click', onclick);
    touch('pointerdown', button.querySelector('svg')!);
    vi.advanceTimersByTime(500);
    expect(document.querySelector('[role="tooltip"]')?.textContent).toBe('Schedule');
    touch('pointerup', button);
    button.click();
    expect(onclick).not.toHaveBeenCalled();
    button.click();
    expect(onclick).toHaveBeenCalledTimes(1);
  });

  it('leaves a quick tap and a scroll gesture alone', () => {
    vi.useFakeTimers();
    stop = installLongPressHints();
    document.body.innerHTML = '<button title="Post">Post</button>';
    const button = document.querySelector('button')!;
    touch('pointerdown', button);
    vi.advanceTimersByTime(100);
    touch('pointerup', button);
    vi.advanceTimersByTime(600);
    expect(document.querySelector('[role="tooltip"]')).toBeNull();
    touch('pointerdown', button, 10, 10);
    touch('pointermove', button, 10, 60);
    vi.advanceTimersByTime(600);
    expect(document.querySelector('[role="tooltip"]')).toBeNull();
  });

  it('ignores mouse input, which has real tooltips', () => {
    vi.useFakeTimers();
    stop = installLongPressHints();
    document.body.innerHTML = '<button title="Post">Post</button>';
    const button = document.querySelector('button')!;
    button.dispatchEvent(new MouseEvent('pointerdown', { bubbles: true }));
    vi.advanceTimersByTime(600);
    expect(document.querySelector('[role="tooltip"]')).toBeNull();
  });
});

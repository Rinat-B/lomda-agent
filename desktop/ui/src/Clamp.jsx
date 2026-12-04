import { useLayoutEffect, useRef, useState } from 'react';
import { t } from './i18n.js';

/**
 * A block cut to a fixed height, with a "more" / "less" button only when the content is cut.
 * Short content renders as before, with no button. The button is a real <button>, so Tab, Enter
 * and Space work, and aria-expanded tells a screen reader whether the rest is shown.
 */
export default function Clamp({ className = '', children }) {
  const ref = useRef(null);
  const [open, setOpen] = useState(false);
  const [cut, setCut] = useState(false);

  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || open) return undefined;
    const measure = () => setCut(el.scrollHeight > el.clientHeight + 1);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, [open, children]);

  const id = useRef(`clamp-${Math.random().toString(36).slice(2)}`).current;
  return (
    <>
      <div id={id} ref={ref} className={`${className} clamp ${open ? 'open' : ''} ${cut && !open ? 'cut' : ''}`}>
        {children}
      </div>
      {(cut || open) && (
        <button type="button" className="btn ghost small clamp-toggle" aria-expanded={open} aria-controls={id}
          onClick={() => setOpen((o) => !o)}>
          {open ? t('show_less') : t('show_more')}
        </button>
      )}
    </>
  );
}

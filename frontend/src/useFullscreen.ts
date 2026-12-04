import { useEffect, useState, type RefObject } from 'react';

export function useFullscreen(target: RefObject<HTMLElement | null>, onError: (message: string) => void) {
  const [active, setActive] = useState(false);
  useEffect(() => {
    const update = () => setActive(document.fullscreenElement === target.current);
    document.addEventListener('fullscreenchange', update);
    return () => document.removeEventListener('fullscreenchange', update);
  }, [target]);
  const toggle = async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else if (target.current?.requestFullscreen) await target.current.requestFullscreen();
      else onError('Diese Ansicht unterstützt kein Browser-Vollbild. Die Bereiche lassen sich über ihre Pfeile einklappen.');
    } catch { onError('Vollbild konnte nicht geöffnet werden. Bitte erneut versuchen.'); }
  };
  return { active, toggle };
}

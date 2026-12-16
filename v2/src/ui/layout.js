// Which of the three layouts is showing. The media queries must match the
// ones in style.css.
const DESKTOP = matchMedia('(min-width: 900px) and (min-height: 561px), (min-width: 1200px)');
const LANDSCAPE = matchMedia('(orientation: landscape) and (max-height: 560px) and (max-width: 1199px)');

// 'desktop' (rail + docked sheet), 'landscape' (rail + side drawer) or 'phone'.
export function layout() {
  return DESKTOP.matches ? 'desktop' : LANDSCAPE.matches ? 'landscape' : 'phone';
}

export function onLayoutChange(fn) {
  DESKTOP.addEventListener('change', fn);
  LANDSCAPE.addEventListener('change', fn);
}

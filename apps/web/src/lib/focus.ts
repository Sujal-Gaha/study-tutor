// True when focus sits on <body>, as after the focused control unmounts; anything else the learner chose.
export function focusWasDropped(): boolean {
  return document.activeElement === null || document.activeElement === document.body
}

// Focusable only while focused, so a later click on blank space cannot ring the whole region.
export function focusRegion(region: HTMLElement): void {
  region.setAttribute('tabindex', '-1')
  region.addEventListener('blur', () => region.removeAttribute('tabindex'), { once: true })
  region.focus()
}

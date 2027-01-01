interface StudioPanel {
  readonly id: string;
  hidden: boolean;
}

interface StudioMoreElements {
  details: {open: boolean; classList: {remove(token: string): void}};
  panel: {style: {maxHeight: string; right: string}};
  trigger: {focus(): void};
}

export function closeStudioMoreMenu(menu: StudioMoreElements, restoreFocus: boolean): boolean {
  if (!menu.details.open) return false;
  menu.details.open = false;
  menu.details.classList.remove('studio-more-up');
  menu.panel.style.maxHeight = '';
  menu.panel.style.right = '';
  if (restoreFocus) menu.trigger.focus();
  return true;
}

export function applyStudioPanelVisibility(panels: Iterable<StudioPanel>, focused: boolean,
    visible: readonly string[], editorId: string, menu: StudioMoreElements): void {
  for (const panel of panels) {
    const hidden = focused && !visible.includes(panel.id);
    // A disclosure belonging to a hidden editor is no longer an active menu.
    // Do not steal focus from the mode/tool control used to leave the editor.
    if (hidden && panel.id === editorId) closeStudioMoreMenu(menu, false);
    panel.hidden = hidden;
  }
}

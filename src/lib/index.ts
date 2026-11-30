// place files you want to import through the `$lib` alias in this folder.

import type { ControlPoint } from "./types";

export function get_cp_name(cp: ControlPoint, control_points: ControlPoint[]) {
  if (cp.options.name) return cp.options.name;
  if (!control_points) return '???';
  const index = control_points.findIndex((c) => c.id === cp.id);
  if (index === -1) return '???';
  if (index === 0) return 'START';
  if (cp.options.kind === 'finish' || (index === control_points.length - 1 && !cp.options.connect_next)) return 'FINISH';
  return `KT${index}`;
}
// A failed request in words for the user: fetch throws TypeError when offline, a proxy answers with an HTML page
export function error_text(e: unknown) {
  if (e instanceof TypeError) return 'Povezava s strežnikom ni uspela. Preveri internetno povezavo in poskusi znova.';
  const message = e instanceof Error ? e.message : `${e}`;
  return message.trimStart().startsWith('<') ? 'Strežnik trenutno ni dosegljiv, poskusi čez nekaj minut.' : message;
}

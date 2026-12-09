// Layout check run by the screenshots script: fields that sit side by side in a form row must have their
// boxes (input, select, textarea, button) start on the same line, whatever the label or hint around them.
const ROWS = ".form-grid, .lineage-toolbar, .studio-open__grid, .studio-commit, .filters";
const BOX = "input:not([type=checkbox]):not([type=radio]), select, textarea, button";

/** Rows of the page whose boxes do not line up: [{ row, boxes: [[text, top], ...] }]. */
export async function misalignedRows(page) {
  return page.evaluate(
    ([rowsSel, boxSel]) => {
      const bad = [];
      for (const grid of document.querySelectorAll(rowsSel)) {
        const rows = new Map();
        for (const cell of grid.children) {
          if (cell.classList.contains("form-grid__wide")) continue;
          const box = cell.matches(boxSel) ? cell : cell.querySelector(boxSel);
          if (!box) continue;
          const key = Math.round(cell.getBoundingClientRect().top);
          if (!rows.has(key)) rows.set(key, []);
          rows.get(key).push([cell.textContent.trim().slice(0, 24), Math.round(box.getBoundingClientRect().top)]);
        }
        for (const boxes of rows.values()) {
          const tops = boxes.map((b) => b[1]);
          if (Math.max(...tops) - Math.min(...tops) > 1) bad.push({ row: grid.className, boxes });
        }
      }
      return bad;
    },
    [ROWS, BOX],
  );
}

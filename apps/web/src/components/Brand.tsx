import { PRODUCT_NAME } from "../brand";

/** The product's mark (three layers, like strata) and name. The browser tab's icon is public/favicon.svg. */
export function Brand() {
  return (
    <div className="brand">
      <svg className="brand__mark" width="24" height="24" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
        <path d="M3 5.5C7 3 10 8 14 5.500S20 5 21 5v4c-3 0-4 2-7 1.500S7 8 3 10z" />
        <path opacity=".7" d="M3 12c4-2 7 2.500 11 1.500s4-2 7-2v3c-3 0-4 2-7 2S7 13.500 3 15z" />
        <path opacity=".4" d="M3 17c4-1.500 7 2 11 1.500s4-1.500 7-1.500v4H3z" />
      </svg>
      <span>{PRODUCT_NAME}</span>
    </div>
  );
}

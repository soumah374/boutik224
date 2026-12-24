/** Le losange de la marque, décoratif : le nom est écrit à côté. */
export function Logo() {
  return (
    <svg
      width="32"
      height="32"
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden="true"
      focusable="false"
    >
      <path d="m16 2 10 10-10 10L6 12z" stroke="currentColor" strokeWidth="2.5" />
      <path d="m16 14 8 8-8 8-8-8z" fill="currentColor" />
      <path d="m3 9 4 4-4 4m26-8-4 4 4 4" stroke="currentColor" strokeWidth="2" />
    </svg>
  );
}

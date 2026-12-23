/** Le losange de la marque, décoratif : le nom est écrit à côté. */
export function Logo() {
  return (
    <svg width="32" height="32" viewBox="0 0 36 36" aria-hidden="true" focusable="false">
      <path
        d="M5 18 18 5l13 13M5 12l13 13 13-13"
        fill="none"
        stroke="currentColor"
        strokeWidth="2.6"
      />
      <path d="m18 17 7 7-7 7-7-7z" fill="currentColor" />
    </svg>
  );
}

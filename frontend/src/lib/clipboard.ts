/** Copies text to the clipboard. Takes an injectable writer so this is
 *  testable under the project's node-environment Vitest config, which has no
 *  `navigator` — production callers omit the second argument and get the
 *  real `navigator.clipboard.writeText`. */
export async function copyText(
  text: string,
  writer: (text: string) => Promise<void> = (t) => navigator.clipboard.writeText(t),
): Promise<void> {
  await writer(text);
}

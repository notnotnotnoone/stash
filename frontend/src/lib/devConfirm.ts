/** The dev demo-loader's confirm gate: the "Load demo data" action stays
 *  disabled until the user types this exact word, per ANTI_CREEP.md Part B
 *  ("user types the word DELETE, not just clicks OK"). */
export const DELETE_CONFIRM_WORD = "DELETE";

export function canConfirmDelete(typed: string): boolean {
  return typed === DELETE_CONFIRM_WORD;
}

/// <reference types="vite/client" />

/** Not one of vite/client's built-in asset types — used once, for the
 *  projector's studio-lighting environment map (see lib/scene.ts). */
declare module "*.hdr" {
  const src: string
  export default src
}

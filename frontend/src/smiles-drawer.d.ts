declare module 'smiles-drawer' {
  class Drawer {
    constructor(options: { width?: number; height?: number; bondThickness?: number });
    draw(tree: unknown, canvas: HTMLCanvasElement, theme: string, isometric: boolean): void;
  }
  function parse(smiles: string, onSuccess: (tree: unknown) => void, onError: () => void): void;
  export default { Drawer, parse };
}

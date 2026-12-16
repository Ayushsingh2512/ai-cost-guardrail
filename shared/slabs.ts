export const layers = [
  ["Auth", "Verify the tenant’s JWT."],
  ["Rate limit", "Check the tenant’s request rate."],
  ["Budget reserve", "Hold the estimated cost before the call."],
  ["Provider call", "Send the approved request to the model."],
  ["Settle and audit", "Settle the actual cost and log usage."],
];
export const lanes = [
  [-1.47, 0.77],
  [-0.71, -0.58],
  [0, 0.77],
  [0.71, -0.58],
  [1.47, 0.77],
];
export function slabArtwork(label?: string) {
  const canvas = document.createElement("canvas");
  canvas.width = 1024;
  canvas.height = label ? 64 : 640;
  const ctx = canvas.getContext("2d")!;
  ctx.strokeStyle = "#a3a5aa";
  ctx.lineWidth = 2;
  ctx.fillStyle = "#f4f4f5";
  if (label) {
    ctx.font = '500 34px "Geist Mono Variable",monospace';
    ctx.fillText(label, 26, 44);
    for (let i = 0; i < 15; i++)
      ctx.fillRect(851 + i * 10, 18, i % 4 ? 2 : 5, 27);
  } else {
    ctx.beginPath();
    ctx.roundRect(22, 22, 980, 596, 26);
    ctx.stroke();
    for (let i = 0; i < 38; i++)
      ctx.fillRect(70 + 24 * i, 40, 2, i % 5 ? 8 : 18);
    for (const [x, z] of lanes) {
      const u = 512 + x * 200,
        v = 320 + z * 200;
      ctx.beginPath();
      ctx.arc(u, v, 31, 0, Math.PI * 2);
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(u, v, 22, 0, Math.PI * 2);
      ctx.fillStyle = "#111216";
      ctx.fill();
      ctx.beginPath();
      ctx.moveTo(u, v - 31);
      ctx.lineTo(u, v - 73);
      ctx.lineTo(u + 40, v - 113);
      ctx.lineTo(u + 100, v - 113);
      ctx.stroke();
    }
    for (const x of [54, 970])
      for (const y of [84, 580]) {
        ctx.beginPath();
        ctx.arc(x, y, 10, 0, Math.PI * 2);
        ctx.stroke();
        ctx.fillRect(x - 6, y - 1, 12, 2);
      }
  }
  return canvas;
}

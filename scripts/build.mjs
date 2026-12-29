#!/usr/bin/env node
// 构建：压缩/混淆 index.html -> dist/index.html（只发布 dist，源码不进 Worker assets）
// - 内嵌大数据常量 DATA / PEAKS 原样保留（压缩它们只会徒增风险）
// - 其余 <script> 用 esbuild 压缩 + 局部变量改名；<style> 做空白压缩
// - 全局入口函数（onclick/onkeydown 里用到的）保留原名，避免内联事件失效
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { transformSync } from 'esbuild';

const src = readFileSync('index.html', 'utf8');

function minifyCss(css) {
  return css
    .replace(/\/\*[\s\S]*?\*\//g, '')
    .replace(/^\s+|\s+$/gm, '')
    .replace(/\s*([{}:;,>])\s*/g, '$1')
    .replace(/;}/g, '}')
    .replace(/\n{2,}/g, '\n')
    .trim();
}

// 页面用到的全局函数：模板/内联事件/动态生成的 onclick、onkeydown 里出现的名字
const KEEP_GLOBALS = [
  'toggleAdv', 'clearAllFilters', 'play', 'handleCoverClick', 'handleWaveClick',
  'handleSeekKeys', 'seekByDelta', 'seekAudio', 'seekByFraction',
];

let out = src;

// 1) 压缩 <style>
out = out.replace(/<style>([\s\S]*?)<\/style>/g, (_, css) => `<style>${minifyCss(css)}</style>`);

// 2) 逐块压缩 <script>（跳过含 DATA=/PEAKS= 大常量的数据块，只压逻辑块）
out = out.replace(/<script>([\s\S]*?)<\/script>/g, (whole, code) => {
  if (/const\s+(DATA|PEAKS)\s*=/.test(code)) return whole; // 数据块原样
  try {
    const r = transformSync(code, {
      loader: 'js',
      minify: true,
      // 压缩只改局部变量名；全局入口靠下方显式保留清单兜底
      keepNames: true,
      legalComments: 'none',
      target: 'es2020',
    });
    let js = r.code;
    // 只对“本块定义过且被 HTML 内联事件引用”的名字告警，避免误报
    const inlineUsed = new Set([...out.matchAll(/(?:onclick|onkeydown)="[^"]*\b([A-Za-z_$][\w$]*)\s*\(/g)].map(m => m[1]));
    for (const name of inlineUsed) {
      const definedHere = new RegExp(`function ${name}\\s*\\(`).test(code) || new RegExp(`\\b${name}\\s*=`).test(code);
      if (definedHere && !new RegExp(`function ${name}\\s*\\(`).test(js) && !new RegExp(`\\b${name}\\s*=`).test(js)) {
        console.warn(`[build] WARN 全局函数 ${name} 在压缩后无法定位，请检查内联事件`);
      }
    }
    return `<script>\n${js}\n</script>`;
  } catch (e) {
    console.warn('[build] esbuild 压缩失败，回退原样:', e.message);
    return whole;
  }
});

// 3) 轻量压缩 HTML 空白（不碰 <script>/<style> 内部与文本内容）
out = out.replace(/>(?![^<]*<script)[^<]*</g, (m) => m); // 保守：不改文本空白，避免误伤中文/数据
out = out.replace(/\n{3,}/g, '\n\n');

mkdirSync('dist', { recursive: true });
writeFileSync('dist/index.html', out, 'utf8');
const before = Buffer.byteLength(src);
const after = Buffer.byteLength(out);
console.log(`[build] dist/index.html ${(after / 1024).toFixed(1)} KiB (原 ${(before / 1024).toFixed(1)} KiB, ${(100 - (after / before) * 100).toFixed(1)}%)`);

/** UserStoryExportApi Mock Adapter — 确定性 Mock */

import type { UserStoryExportApi, ExportStoriesRequest, ExportStoriesResult } from './export-interface';
import { ExportHttpError } from './export-http';

const MOCK_DELAY_MS = 200;

function delay(): Promise<void> {
  return new Promise((r) => setTimeout(r, MOCK_DELAY_MS));
}

function encodeUtf8Bom(text: string): Uint8Array {
  const bom = new Uint8Array([0xef, 0xbb, 0xbf]);
  const encoder = new TextEncoder();
  const textBytes = encoder.encode(text);
  const result = new Uint8Array(bom.length + textBytes.length);
  result.set(bom);
  result.set(textBytes, bom.length);
  return result;
}

function buildMarkdownContent(storyIds: string[], scope: string): string {
  const lines = [
    '# 用户故事导出',
    '',
    `导出范围: ${scope === 'selected' ? '当前 Story' : '全部已采用 Story'}`,
    `导出时间: 2026-08-01T12:00:00Z`,
    `Story 数量: ${storyIds.length}`,
    '',
    ...storyIds.map((_id, i) => {
      const num = i + 1;
      return [
        `## Story ${num}: 用户故事 #${num}`,
        '',
        '**作为** 普通用户',
        '**我希望** 安全登录系统',
        '**以便** 保护个人数据安全',
        '',
        '### 验收标准',
        '',
        '- 用户可使用用户名和密码登录',
        '- 密码错误时显示错误提示',
        '- 连续 5 次失败后锁定账户 15 分钟',
        '',
        `> 来源: Mock ${_id.slice(0, 8)}`,
        '',
      ].join('\n');
    }),
  ];
  return lines.join('\n');
}

function buildTxtContent(storyIds: string[], scope: string): string {
  const lines = [
    '用户故事导出',
    '============',
    '',
    `导出范围: ${scope === 'selected' ? '当前 Story' : '全部已采用 Story'}`,
    `导出时间: 2026-08-01T12:00:00Z`,
    `Story 数量: ${storyIds.length}`,
    '',
    ...storyIds.map((_id, i) => {
      const num = i + 1;
      return [
        `Story ${num}: 用户故事 #${num}`,
        '----------------------------------------',
        `作为 普通用户`,
        `我希望 安全登录系统`,
        `以便 保护个人数据安全`,
        '',
        '验收标准:',
        '  - 用户可使用用户名和密码登录',
        '  - 密码错误时显示错误提示',
        '  - 连续 5 次失败后锁定账户 15 分钟',
        '',
      ].join('\n');
    }),
  ];
  return lines.join('\n');
}

/**
 * 创建最小合法 XLSX（ZIP 格式）。
 * 不引入额外依赖，仅用于 Mock 测试。
 */
function buildMinimalXlsx(): Uint8Array {
  // 最小合法 XLSX：空 ZIP with [Content_Types].xml + xl/workbook.xml + xl/worksheets/sheet1.xml + _rels/.rels
  // 使用确定性字节序列 — 一个仅含工作簿结构的空 XLSX
  const files: Record<string, Uint8Array> = {
    '[Content_Types].xml': new TextEncoder().encode(
      '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">' +
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>' +
        '<Default Extension="xml" ContentType="application/xml"/>' +
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>' +
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' +
        '</Types>',
    ),
    '_rels/.rels': new TextEncoder().encode(
      '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' +
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>' +
        '</Relationships>',
    ),
    'xl/workbook.xml': new TextEncoder().encode(
      '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">' +
        '<sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets>' +
        '</workbook>',
    ),
    'xl/_rels/workbook.xml.rels': new TextEncoder().encode(
      '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' +
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>' +
        '</Relationships>',
    ),
    'xl/worksheets/sheet1.xml': new TextEncoder().encode(
      '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData/></worksheet>',
    ),
  };

  // 构建 ZIP
  const chunks: Uint8Array[] = [];
  const centralDir: { name: string; offset: number; crc: number; size: number }[] = [];
  let offset = 0;

  for (const [name, data] of Object.entries(files)) {
    const localHeader = buildLocalFileHeader(name, data);
    chunks.push(localHeader);
    chunks.push(data);
    centralDir.push({
      name,
      offset,
      crc: crc32(data),
      size: data.length,
    });
    offset += localHeader.length + data.length;
  }

  const cdOffset = offset;
  for (const entry of centralDir) {
    const cdHeader = buildCentralDirectoryEntry(entry);
    chunks.push(cdHeader);
    offset += cdHeader.length;
  }

  const eocd = buildEOCD(centralDir.length, cdOffset, offset - cdOffset);
  chunks.push(eocd);

  const totalLen = chunks.reduce((s, c) => s + c.length, 0);
  const result = new Uint8Array(totalLen);
  let pos = 0;
  for (const c of chunks) {
    result.set(c, pos);
    pos += c.length;
  }
  return result;
}

function buildLocalFileHeader(name: string, data: Uint8Array): Uint8Array {
  const nameBytes = new TextEncoder().encode(name);
  const header = new Uint8Array(30 + nameBytes.length);
  const view = new DataView(header.buffer);
  view.setUint32(0, 0x04034b50, true); // local file header signature
  view.setUint16(4, 20, true); // version needed
  view.setUint16(6, 0, true); // flags
  view.setUint16(8, 0, true); // compression: stored
  view.setUint16(10, 0, true); // mod time
  view.setUint16(12, 0, true); // mod date
  view.setUint32(14, crc32(data), true);
  view.setUint32(18, data.length, true);
  view.setUint32(22, data.length, true);
  view.setUint16(26, nameBytes.length, true);
  view.setUint16(28, 0, true); // extra field length
  header.set(nameBytes, 30);
  return header;
}

function buildCentralDirectoryEntry(entry: {
  name: string;
  offset: number;
  crc: number;
  size: number;
}): Uint8Array {
  const nameBytes = new TextEncoder().encode(entry.name);
  const header = new Uint8Array(46 + nameBytes.length);
  const view = new DataView(header.buffer);
  view.setUint32(0, 0x02014b50, true);
  view.setUint16(4, 20, true); // version made by
  view.setUint16(6, 20, true); // version needed
  view.setUint16(8, 0, true); // flags
  view.setUint16(10, 0, true); // compression
  view.setUint16(12, 0, true); // mod time
  view.setUint16(14, 0, true); // mod date
  view.setUint32(16, entry.crc, true);
  view.setUint32(20, entry.size, true);
  view.setUint32(24, entry.size, true);
  view.setUint16(28, nameBytes.length, true);
  view.setUint16(30, 0, true); // extra field
  view.setUint16(32, 0, true); // comment
  view.setUint16(34, 0, true); // disk
  view.setUint16(36, 0, true); // internal attr
  view.setUint32(38, 0, true); // external attr
  view.setUint32(42, entry.offset, true);
  header.set(nameBytes, 46);
  return header;
}

function buildEOCD(entries: number, cdOffset: number, cdSize: number): Uint8Array {
  const header = new Uint8Array(22);
  const view = new DataView(header.buffer);
  view.setUint32(0, 0x06054b50, true);
  view.setUint16(4, 0, true); // disk
  view.setUint16(6, 0, true); // start disk
  view.setUint16(8, entries, true);
  view.setUint16(10, entries, true);
  view.setUint32(12, cdSize, true);
  view.setUint32(16, cdOffset, true);
  view.setUint16(20, 0, true); // comment length
  return header;
}

/** 简单 CRC32（查表法），用于最小 XLSX ZIP */
function crc32(data: Uint8Array): number {
  let crc = 0xffffffff;
  for (const b of data) {
    crc ^= b;
    for (let i = 0; i < 8; i++) {
      crc = crc & 1 ? (crc >>> 1) ^ 0xedb88320 : crc >>> 1;
    }
  }
  return (crc ^ 0xffffffff) >>> 0;
}

// ── Mock Factory ──

export type ExportMockScenario = 'default' | 'error-422' | 'error-404' | 'error-500';

export function createMockUserStoryExportApi(
  scenario: ExportMockScenario = 'default',
): UserStoryExportApi {
  return {
    async exportStories(
      req: ExportStoriesRequest,
    ): Promise<ExportStoriesResult> {
      await delay();

      // ── Error scenarios ──
      if (scenario === 'error-422') {
        const detail = req.scope === 'all_adopted'
          ? '会话中存在未采用版本的 Story，请先为所有 Story 采用版本后再导出全部'
          : '当前 Story 没有采用版本，请先采用一个版本后再导出';
        throw new ExportHttpError(422, '输入数据不合法', detail);
      }
      if (scenario === 'error-404') {
        throw new ExportHttpError(404, '未找到请求的资源', 'Session 不存在');
      }
      if (scenario === 'error-500') {
        throw new ExportHttpError(500, '服务内部错误，请稍后重试');
      }

      // ── Normal export ──
      const storyIds = req.storyIds ?? ['mock-story-001'];
      const scope = req.scope;

      let data: Uint8Array;
      let mediaType: string;
      let extension: string;

      switch (req.format) {
        case 'markdown': {
          const md = buildMarkdownContent(storyIds, scope);
          data = encodeUtf8Bom(md);
          mediaType = 'text/markdown; charset=utf-8';
          extension = 'md';
          break;
        }
        case 'txt': {
          const txt = buildTxtContent(storyIds, scope);
          data = encodeUtf8Bom(txt);
          mediaType = 'text/plain; charset=utf-8';
          extension = 'txt';
          break;
        }
        case 'xlsx': {
          data = buildMinimalXlsx();
          mediaType =
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
          extension = 'xlsx';
          break;
        }
        default: {
          data = encodeUtf8Bom('');
          mediaType = 'application/octet-stream';
          extension = 'bin';
        }
      }

      const filename = `ReqPilot_Mock项目_用户故事_20260801-1200.${extension}`;

      return {
        blob: new Blob([data], { type: mediaType }),
        filename,
        mediaType,
      };
    },
  };
}

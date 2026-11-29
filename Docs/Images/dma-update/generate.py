"""Regenerate the explanatory SVG figures for DMA_PROJECT_UPDATE.md.

These are event-order illustrations of documented failures, not VCD exports
or electrical timing measurements. Run with Python 3; no dependencies needed.
"""
from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parent
INK, MUTED, BLUE, RED, GREEN = '#172b4d', '#52657a', '#2563eb', '#b42318', '#087f5b'


class Figure:
    def __init__(self, title, description, height):
        self.parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1160" height="{height}" viewBox="0 0 1160 {height}" role="img" aria-labelledby="title desc">',
                      f'<title id="title">{escape(title)}</title><desc id="desc">{escape(description)}</desc>',
                      f'<rect width="1160" height="{height}" fill="#ffffff"/>',
                      '<g font-family="Arial, Helvetica, sans-serif">']

    def text(self, x, y, value, size=16, color=INK, weight='normal', anchor='start'):
        self.parts.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{escape(value)}</text>')

    def rect(self, x, y, w, h, fill='#f1f5f9', stroke='none', radius=6):
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{fill}" stroke="{stroke}"/>')

    def line(self, x1, y1, x2, y2, color='#d5dfe9', width=1, dash=False):
        self.parts.append(f'<path d="M{x1},{y1} L{x2},{y2}" fill="none" stroke="{color}" stroke-width="{width}"'+ (' stroke-dasharray="4 5"' if dash else '') + '/>')

    def wave(self, y, changes, color=BLUE, end=1110):
        # Event coordinates, not clock cycles. High = logical assertion.
        d = f'M{changes[0][0]},{y - 18 * changes[0][1]}'
        for x, value in changes[1:]:
            d += f' H{x} V{y - 18 * value}'
        d += f' H{end}'
        self.parts.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="3"/>')

    def cell(self, x, y, w, value, color=INK, fill='#f1f5f9'):
        self.rect(x, y - 22, w, 30, fill)
        self.text(x+w/2, y, value, 15, color, anchor='middle')

    def save(self, name):
        (OUT/name).write_text('\n'.join(self.parts+['</g></svg>'])+'\n', encoding='utf-8')


def tail():
    f = Figure('Partial-tail retirement: before and after',
               'Before: retiring a three-byte tail decrements a zero complete-entry count to eight, causing eight extra longword writes. After: no decrement for the partial tail, and only the padded four-byte write occurs.', 744)
    f.text(30, 37, 'A partial tail is not a complete FIFO entry', 25, weight='bold')
    f.text(30, 64, 'SCSI → memory, three-byte example with STERM. Event order only; spacing is not elapsed time.', 16, MUTED)
    for top, fixed in [(95, False), (390, True)]:
        color = GREEN if fixed else RED
        f.rect(20, top, 1120, 275, '#f8fafc', '#d5dfe9')
        f.text(38, top+30, 'AFTER — classify the tail and retire it once' if fixed else 'BEFORE — partial-tail decrement makes zero become eight', 20, color, 'bold')
        for x, a, b in [(285,'Tail buffered','3 valid bytes'),(465,'Flush / dispatch','partial entry'),(670,'Tail accepted','retire entry'),(880,'Later activity','compressed'),(1070,'End','of sequence')]:
            f.text(x,top+60,a,13,MUTED,anchor='middle');f.text(x,top+77,b,13,MUTED,anchor='middle')
            f.line(x,top+85,x,top+250,dash=True)
        for offset, label in [(110,'Complete-entry count'),(153,'Decrement request'),(196,'Memory writes'),(239,'Bytes written so far')]:
            f.text(38,top+offset,label,16)
        f.cell(270,top+110,380,'0')
        f.cell(670,top+110,160,'0' if fixed else '8',color)
        f.cell(845,top+110,260,'0' if fixed else '7 → … → 0',color)
        changes=[(270,0)] if fixed else [(270,0),(670,1),(700,0),(845,0),(855,1),(875,0),(910,0),(920,1),(940,0)]
        f.wave(top+159,changes,color)
        if not fixed:f.text(987,top+152,'… × 8',14,RED)
        else:f.text(835,top+150,'No decrement for this tail',14,GREEN)
        f.cell(270,top+196,280,'Waiting')
        f.cell(565,top+196,195,'1 × 4-byte write',color)
        f.cell(775,top+196,330,'Bus released; no extra writes' if fixed else '8 extra × 4-byte writes',color,'#e9f8f1' if fixed else '#fff0ee')
        f.cell(270,top+239,380,'0')
        f.cell(670,top+239,160,'4',color)
        f.cell(845,top+239,260,'4' if fixed else '8 → … → 36',color)
    f.text(30,700,'The complete-entry counter can be zero while one, two or three valid bytes remain in a partial entry.',16)
    f.text(30,725,'Extra decrement pulses and writes are compressed. The figure shows causality, not register-edge alignment.',14,MUTED)
    f.save('partial-tail-before-after.svg')


def flush():
    f=Figure('Software-visible flush completion: before and after',
             'Illustrative one-byte interrupted read with a delayed bus grant. Before, software sees empty and stops before memory receives data. After, status stays not empty while flush is pending, and becomes empty only after the padded write completes and the bus is released.',878)
    f.text(30,37,'Empty storage is not the same as a completed flush',25,weight='bold')
    f.text(30,64,'One-byte interrupted SCSI read; delayed grant. Logical assertions, not active-low socket signals.',16,MUTED)
    events=[(280,'FLUSH','requested'),(435,'First status','poll'),(600,'Bus becomes','available'),(760,'Memory','accepts write'),(915,'Bus','released'),(1070,'Later status','poll')]
    for top,fixed in [(95,False),(460,True)]:
        color=GREEN if fixed else RED
        f.rect(20,top,1120,345,'#f8fafc','#d5dfe9')
        f.text(38,top+30,'AFTER — keep completion pending until the write is finished' if fixed else 'BEFORE — an early empty status allows STOP to discard the tail',20,color,'bold')
        for x,a,b in events:
            f.text(x,top+60,a,13,MUTED,anchor='middle');f.text(x,top+77,b,13,MUTED,anchor='middle')
            f.line(x,top+85,x,top+320,dash=True)
        for offset,label in [(112,'Raw FIFOEMPTY'),(156,'FLUSHFIFO pending'),(200,'Status: FIFO empty'),(244,'Committed bytes'),(296,'Software / result')]:f.text(38,top+offset,label,16)
        f.wave(top+118,[(255,1)],BLUE)
        if fixed:
            f.wave(top+162,[(255,0),(280,1),(915,0)],color)
        else:
            f.wave(top+162,[(255,0),(280,1)],color,end=495)
            f.cell(515,top+156,590,'Post-STOP internal state omitted',MUTED)
        f.wave(top+206,[(255,1),(280,0),(915,1)] if fixed else [(255,1)],color)
        f.cell(255,top+244,485 if fixed else 850,'0')
        if fixed:f.cell(760,top+244,345,'2 = one byte + one padding byte',GREEN,'#e9f8f1')
        if fixed:
            f.cell(340,top+296,210,'Poll: not empty',GREEN)
            f.cell(590,top+296,300,'Complete pending memory write',GREEN)
            f.cell(930,top+296,175,'Empty → STOP',GREEN,'#e9f8f1')
        else:
            f.cell(340,top+296,210,'Poll: empty → STOP',RED,'#fff0ee')
            f.cell(590,top+296,515,'No write: STOP already ended the transfer',RED,'#fff0ee')
    f.text(30,840,'After the fix: software-visible empty = raw FIFOEMPTY AND NOT FLUSHFIFO.',17,weight='bold')
    f.text(30,864,'Event order only, not a VCD trace. Memory acceptance and bus release occur only in the AFTER sequence.',14,MUTED)
    f.save('flush-completion-before-after.svg')


def footprint():
    f=Figure('The payload can be correct while nearby memory is corrupted',
             'Both versions write the correct three payload bytes and one padding byte. Before the fix, another 32 bytes outside the allowed destination span are overwritten. After the fix those 32 bytes are untouched.',325)
    f.text(30,37,'Why checking the payload alone missed the overrun',25,weight='bold')
    f.text(30,66,'Three-byte payload: A4 ED 36. The allowed destination span is four bytes, including one padding byte.',16,MUTED)
    for y,fixed in [(140,False),(235,True)]:
        f.text(30,y,'AFTER' if fixed else 'BEFORE',18,GREEN if fixed else RED,'bold')
        for x,label in [(170,'A4'),(250,'ED'),(330,'36'),(410,'pad')]:f.cell(x,y,70,label,INK,'#e9f8f1' if label!='pad' else '#e8efff')
        f.cell(510,y,600,'Next 32 bytes untouched' if fixed else 'Next 32 bytes overwritten — outside the buffer',GREEN if fixed else RED,'#e9f8f1' if fixed else '#fff0ee')
        f.text(170,y+33,'$00101000–$00101003: allowed',14,MUTED)
        f.text(510,y+33,'$00101004–$00101023: must remain untouched',14,MUTED)
    f.text(30,305,'The padding byte has no required value. Every write beyond it is a failure, even when A4 ED 36 is correct.',15)
    f.save('destination-footprint.svg')


if __name__=='__main__':
    tail();flush();footprint()

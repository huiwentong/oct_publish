import re
import json
import subprocess
from pprint import pprint
from pathlib import Path

FPS = 24  # 根据你的工程实际帧率修改


def tc_to_frames(tc, fps=FPS):
    h, m, s, f = map(int, tc.split(':'))
    return h * 3600 * fps + m * 60 * fps + s * fps + f


def frames_to_seconds(frames, fps=FPS):
    return frames / fps


# 匹配带 4 个时间码的 EDL 事件行。C 是硬切，D/W 等转场会额外带转场长度。
EVENT_PATTERN = re.compile(
    r'^(?P<event>\d{3})\s+'
    r'(?P<reel>\S+)\s+'
    r'(?P<track>\S+)\s+'
    r'(?P<edit_type>[CDW])'
    r'(?:\s+(?P<transition_duration>\d{3}))?\s+'
    r'(?P<src_in>\d{2}:\d{2}:\d{2}:\d{2})\s+'
    r'(?P<src_out>\d{2}:\d{2}:\d{2}:\d{2})\s+'
    r'(?P<rec_in>\d{2}:\d{2}:\d{2}:\d{2})\s+'
    r'(?P<rec_out>\d{2}:\d{2}:\d{2}:\d{2})'
)

FROM_CLIP_NAME_PATTERN = re.compile(
    r'^\*\s*FROM CLIP NAME:\s*(?P<name>.+?)\s*$'
)
TO_CLIP_NAME_PATTERN = re.compile(
    r'^\*\s*TO CLIP NAME:\s*(?P<name>.+?)\s*$'
)
EFFECT_NAME_PATTERN = re.compile(
    r'^EFFECTS? NAME IS\s+(?P<name>.+?)\s*$',
    re.IGNORECASE,
)


def parse_edl(edl_path, fps=FPS, sequence_name=None):
    """
    解析 EDL，返回镜头列表。每个镜头包含：
      event: 事件号
      clip_name: CLIP NAME
      src_in/src_out: 源时间码（帧）
      rec_in/rec_out: 记录时间线（帧）—— 拆分用
      duration: 时长（帧）
      order: 剪辑顺序（按 EDL 行出现顺序，从 1 开始）
      transition: 转场类型（普通硬切为 None，叠化为 "D"）
      transition_duration: 转场时长（帧；普通硬切为 0）
      transition_name: EDL 中的效果名（如 CROSS DISSOLVE）
      from_clip_name/to_clip_name: 叠化前后的片段名
      transition_out/transition_out_duration: 当前片段向后参与转场的长度

    CMX EDL 的叠化通常用两行表示：先出现一个零时长的 C 行标记
    转场开始，再出现事件号相同的 D/W 行。这里按事件号合并两行，
    以 D/W 行的时间码作为真实片段范围；片段名采用 TO CLIP NAME，
    因为该行时间范围对应进入转场后的片段。转场的重叠区间属于
    incoming 片段开头，因此会同步向后扩展 outgoing 片段的记录/源
    出点和时长，使两个片段的 rec 区间真实重叠。
    """
    event_blocks = []
    current_block = None

    def start_block(match):
        return {
            'event': match.group('event'),
            'lines': [match.groupdict()],
            'from_clip_name': None,
            'to_clip_name': None,
            'transition_name': None,
        }

    def finish_block(block, order):
        lines = block['lines']
        # 同一事件号中的 D/W 行承载真实时间范围，零时长 C 行只是转场标记。
        transition_lines = [
            item for item in lines if item['edit_type'] != 'C'
        ]
        primary = transition_lines[-1] if transition_lines else lines[-1]
        is_transition = bool(transition_lines)

        from_clip_name = block['from_clip_name']
        to_clip_name = block['to_clip_name']
        if is_transition:
            clip_name = to_clip_name or from_clip_name
        else:
            clip_name = from_clip_name or to_clip_name

        clip = {
            'event': block['event'],
            'clip_name': clip_name,
            'src_in': tc_to_frames(primary['src_in'], fps),
            'src_out': tc_to_frames(primary['src_out'], fps),
            'rec_in': tc_to_frames(primary['rec_in'], fps),
            'rec_out': tc_to_frames(primary['rec_out'], fps),
            'order': order,
            'transition': primary['edit_type'] if is_transition else None,
            'transition_duration': (
                int(primary['transition_duration'] or 0)
                if is_transition else 0
            ),
            'transition_name': block['transition_name'],
            'transition_out': None,
            'transition_out_duration': 0,
            'transition_out_name': None,
            'from_clip_name': from_clip_name,
            'to_clip_name': to_clip_name,
        }
        return clip

    with open(edl_path, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            m = EVENT_PATTERN.match(line)
            if m:
                event = m.group('event')
                if current_block is not None \
                        and current_block['event'] == event:
                    current_block['lines'].append(m.groupdict())
                else:
                    if current_block is not None:
                        event_blocks.append(current_block)
                    current_block = start_block(m)
                continue

            if current_block is None:
                continue

            cm = FROM_CLIP_NAME_PATTERN.match(line)
            if cm:
                current_block['from_clip_name'] = cm.group('name')
                continue

            cm = TO_CLIP_NAME_PATTERN.match(line)
            if cm:
                current_block['to_clip_name'] = cm.group('name')
                continue

            cm = EFFECT_NAME_PATTERN.match(line)
            if cm:
                current_block['transition_name'] = cm.group('name')

    if current_block is not None:
        event_blocks.append(current_block)

    clips = []
    for order, block in enumerate(event_blocks, start=1):
        c = finish_block(block, order)
        
        c['duration'] = c['rec_out'] - c['rec_in']
        if c['duration'] <= 0:
            raise ValueError(f"事件 {c['event']} 记录出点 <= 入点，EDL 可能有误")
        if c['clip_name'] is None:
            # 兜底命名，避免后续 None
            c['clip_name'] = f"clip_{c['event']}"
        
        if not c['clip_name'].startswith(sequence_name):
            continue

        # 普通硬切也补齐 FROM/TO 字段，保证返回结构一致。
        if c['from_clip_name'] is None:
            c['from_clip_name'] = c['clip_name']
        if c['to_clip_name'] is None:
            c['to_clip_name'] = c['clip_name']

        clips.append(c)

    # EDL 把叠化重叠区间编码在 incoming 片段的开头。为了让返回的
    # rec_in/rec_out 也能直接体现叠画，需要把 outgoing 片段延长到
    # 转场结束位置；incoming 片段时间范围保持不变。
    for index, c in enumerate(clips):
        transition_duration = c['transition_duration']
        if not c['transition'] or transition_duration <= 0 or index == 0:
            continue

        previous = clips[index - 1]
        overlap_end = c['rec_in'] + transition_duration
        extension = max(0, overlap_end - previous['rec_out'])
        previous['rec_out'] += extension
        previous['src_out'] += extension
        previous['duration'] += extension
        previous['to_clip_name'] = c['clip_name']
        previous['transition_out'] = c['transition']
        previous['transition_out_duration'] = transition_duration
        previous['transition_out_name'] = c['transition_name']

    return clips


def split_video(video_path, clips, out_dir, fps=FPS):
    """
    用 ffmpeg 按记录时间线精确拆分视频。
    每段输出命名为 {clip_name}.mp4（或保持原扩展名）。
    使用 -ss / -to 基于帧精确到帧，配合 -avoid_negative_ts 保证无偏移。
    """
    video_path = Path(video_path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    suffix = video_path.suffix  # 保留原扩展名
    results = []

    for c in clips:
        start_sec = frames_to_seconds(c['rec_in'], fps)
        end_sec = frames_to_seconds(c['rec_out'], fps)
        out_file = out_dir / f"{c['clip_name']}{suffix}"

        # -ss 放在 -i 前面是快速定位，但为了帧精确，这里放后面并配合 -to
        # 用 -ss 在 -i 之后 + 重新编码，保证帧级精确
        cmd = [
            'ffmpeg', '-y',
            '-ss', f"{start_sec:.6f}",        # 移到 -i 前面
            '-to', f"{end_sec:.6f}",          # 移到 -i 前面
            '-i', str(video_path),
            '-map', '0:v:0', '-map', '0:a?',
            '-c:v', 'libx264', '-preset', 'medium', '-crf', '16',
            '-pix_fmt', 'yuv420p',             # 显式指定通用像素格式
            '-c:a', 'aac', '-b:a', '192k',
            '-movflags', '+faststart',
            str(out_file),
        ]
        print(f"[{c['order']:03d}] {c['clip_name']}: "
              f"{start_sec:.3f}s → {end_sec:.3f}s ({c['duration']}f)")
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
        results.append(out_file)

    return results


def split_audio(video_path, clips, out_dir, fps=FPS):
    """
    用 ffmpeg 按记录时间线拆分视频中的音频轨。
    输出为独立音频文件，命名为 {clip_name}.wav。
    - 使用重新编码，确保每个切点采样级精确
    - wav(PCM s16le) 无损，兼容性最好
    """
    video_path = Path(video_path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    results = []

    for c in clips:
        start_sec = frames_to_seconds(c['rec_in'], fps)
        end_sec = frames_to_seconds(c['rec_out'], fps)
        out_file = out_dir / f"{c['clip_name']}.wav"   # ← 改扩展名

        cmd = [
            'ffmpeg', '-y',
            '-ss', f"{start_sec:.6f}",
            '-to', f"{end_sec:.6f}",
            '-i', str(video_path),
            '-map', '0:a:0',
            '-vn',
            '-c:a', 'pcm_s16le',
            '-ar', '44100',
            '-ac', '2',
            str(out_file),
        ]
        print(f"[{c['order']:03d}] {c['clip_name']}: "
              f"{start_sec:.3f}s → {end_sec:.3f}s ({c['duration']}f)")
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
        results.append(out_file)

    return results

def build_json(clips, fps=FPS):
    """
    生成 JSON：按剪辑顺序记录
    {镜头名称: {持续时长, 剪辑入点(帧), 剪辑出点(帧), 剪辑顺序}}
    """
    data = {}
    for c in clips:
        data[c['clip_name']] = {
            'duration': c['duration'],
            'cut_in': c['rec_in'],
            'cut_out': c['rec_out'],
            'order': c['order'],
        }
    return data


def main(edl_path, video_path, out_dir, json_path, fps=FPS):
    clips = parse_edl(edl_path, fps=fps)
    print(f"解析到 {len(clips)} 个镜头")
    pprint(clips)

    # 可选：检查时间线是否有重叠（叠化）
    for i in range(1, len(clips)):
        prev, cur = clips[i-1], clips[i]
        if cur['rec_in'] < prev['rec_out']:
            overlap = prev['rec_out'] - cur['rec_in']
            expected_overlap = cur.get('transition_duration', 0)
            if overlap > expected_overlap:
                print(f"⚠️ 非转场重叠：{prev['clip_name']} 与 {cur['clip_name']} "
                      f"重叠 {overlap} 帧（{overlap/fps:.3f}s）")

    split_video(video_path, clips, out_dir, fps=fps)

    data = build_json(clips, fps=fps)
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"JSON 已写入：{json_path}")
    return clips, data


if __name__ == '__main__':
    # main(
    #     edl_path='P:/MK2/20_Publish/Publish_history/s26/s26.edl',
    #     video_path='P:/MK2/20_Publish/Publish_history/s26/MK2_s26_story-edit_V03_20261117_pub_to_lay.mov',   # 你 EDL 导出的视频
    #     out_dir='C:/Users/huiwentong/Desktop/temp/edltest',
    #     json_path='C:/Users/huiwentong/Desktop/temp/edltest/clips.json',
    #     fps=24,
    # )
    pprint(parse_edl('P:/MK2/20_Publish/s06/20261118_pub_to_lay/MK2_s06_story-bk-edit_v03_20261118_pub_to_lay.edl', fps=24))

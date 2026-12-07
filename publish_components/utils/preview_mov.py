# -*- coding: utf-8 -*-
"""拼接完整视频，统一流参数以支持不同来源的 MOV。"""
import json
import os
import shutil
import subprocess
import tempfile


def _run(args):
    command = ['rez-env', 'ffmpeg', '--'] + args
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise RuntimeError('Command: {}\n{}'.format(
            subprocess.list2cmdline(command),
            result.stderr.decode('utf-8', errors='replace')))
    return result.stdout


def concat_mov(files, output):
    """按列表顺序拼接。单文件直接复制，多文件统一到首个视频的尺寸和帧率。

    音频统一为立体声 48kHz，缺少音轨的片段补静音，保留完整画面时长。
    使用临时输出，编码失败时不覆盖既有版本预览。
    """
    if not files:
        raise ValueError('没有可拼接的视频')
    output = os.path.abspath(output)
    if len(files) == 1:
        if os.path.normcase(os.path.abspath(files[0])) != os.path.normcase(output):
            shutil.copy2(files[0], output)
        return

    with tempfile.TemporaryDirectory(prefix='preview_mov_', dir=os.path.dirname(output)) as temp_dir:
        width = height = fps = None
        durations = []
        for index, path in enumerate(files):
            info = json.loads(_run([
                'ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', path,
            ]))
            video = next(stream for stream in info['streams'] if stream['codec_type'] == 'video')
            duration = float(video.get('duration') or info.get('format', {}).get('duration') or 0)
            if duration <= 0:
                raise ValueError('无法读取视频时长: {}'.format(path))
            durations.append(duration)
            if width is None:
                # H.264 / yuv420p 要求偶数尺寸。
                width = (int(video['width']) + 1) // 2 * 2
                height = (int(video['height']) + 1) // 2 * 2
                fps = video.get('avg_frame_rate') or video.get('r_frame_rate')
                if not fps or fps == '0/0':
                    fps = '24'
            has_audio = any(stream['codec_type'] == 'audio' for stream in info['streams'])
            args = ['ffmpeg', '-v', 'error', '-y', '-i', path]
            if not has_audio:
                args += ['-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo']
            args += [
                '-map', '0:v:0', '-map', '0:a:0' if has_audio else '1:a:0',
                '-vf', ('scale={w}:{h}:force_original_aspect_ratio=decrease,'
                        'pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,setpts=PTS-STARTPTS,fps={fps}').format(
                            w=width, h=height, fps=fps),
                '-c:v', 'libx264', '-preset', 'fast', '-crf', '18', '-pix_fmt', 'yuv420p',
                '-c:a', 'aac', '-ar', '48000', '-ac', '2', '-af', 'asetpts=PTS-STARTPTS,apad',
                '-t', str(duration),
                os.path.join(temp_dir, '{}.mov'.format(index)),
            ]
            _run(args)

        # 使用生成的纯数字相对路径，避免源路径中的引号、中文影响列表解析。
        list_path = os.path.join(temp_dir, 'concat.txt')
        with open(list_path, 'w', encoding='utf-8') as handle:
            for index in range(len(files)):
                handle.write("file '{}.mov'\n".format(index))
                handle.write('duration {}\n'.format(durations[index]))
        result_path = os.path.join(temp_dir, 'result.mov')
        # FFmpeg 4 在 Windows 上无法用反斜杠列表路径解析相对片段路径，
        # 会把 0.mov 当成当前目录下的文件。使用正斜杠保留列表目录作为基准。
        ffmpeg_list_path = list_path.replace('\\', '/')
        _run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0',
              '-i', ffmpeg_list_path, '-c', 'copy', '-movflags', '+faststart', result_path])
        os.replace(result_path, output)

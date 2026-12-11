"""영상을 터미널에 색깔 글자로 재생한다. 사용법: python3 ascii_video.py [영상경로]"""
import os, shutil, subprocess, sys, time
import cv2
import imageio_ffmpeg
import numpy as np
import sounddevice as sd

VIDEO = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "wonderwall-jude.mp4")
RAMP = np.array(list(" .:-=+*#%@"))      # 어두운 칸 → 밝은 칸
CLAHE = cv2.createCLAHE(3.0, (4, 4))


def render(frame, cols, rows):
    hsv = cv2.cvtColor(cv2.resize(frame, (cols, rows), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2HSV)
    v = CLAHE.apply(hsv[:, :, 2]) / 255                   # 부분 대비를 늘려 어두운 얼굴도 보이게
    hsv[:, :, 1] = np.minimum(hsv[:, :, 1] * 1.5, 255)    # 채도 올리기
    hsv[:, :, 2] = 90 + v * 165                           # 글자 색은 최소 90 밝기
    rgb = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB) // 16 * 16 # 16단계로 묶어 색 코드 수를 줄인다
    chars = np.where(v < 0.12, " ", RAMP[(v * 9.99).astype(int)])

    out = ["\033[H"]
    for cy in range(rows):
        last = None
        for cx in range(cols):
            c = chars[cy, cx]
            if c != " " and (col := tuple(rgb[cy, cx])) != last:
                out.append("\033[38;2;%d;%d;%dm" % col)
                last = col
            out.append(c)
        out.append("\n")
    return "".join(out)[:-1]


def load_audio(path, rate=44100):
    """pip로 받은 ffmpeg로 영상의 소리를 (샘플 수, 2) float32 배열로 통째로 푼다. 소리가 없으면 None."""
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-i", path, "-vn", "-f", "f32le", "-ac", "2", "-ar", str(rate), "-"]
    raw = subprocess.run(cmd, capture_output=True).stdout
    return (np.frombuffer(raw, np.float32).reshape(-1, 2), rate) if raw else (None, 0)


def play_audio(samples, rate):
    pos = 0

    def fill(out, frames, _time, _status):
        nonlocal pos
        chunk = samples[pos:pos + frames]
        out[:len(chunk)] = chunk
        out[len(chunk):] = 0
        pos += frames

    stream = sd.OutputStream(rate, channels=2, dtype="float32", callback=fill)
    stream.start()
    return stream


if os.name == "nt":                                       # 윈도우 콘솔이 색 코드를 글자로 찍지 않고 해석하게 한다
    import ctypes
    k32, mode = ctypes.windll.kernel32, ctypes.c_uint()
    out = k32.GetStdHandle(-11)
    k32.GetConsoleMode(out, ctypes.byref(mode))
    k32.SetConsoleMode(out, mode.value | 0x4)             # ENABLE_VIRTUAL_TERMINAL_PROCESSING

cap = cv2.VideoCapture(VIDEO)
if not cap.isOpened():
    sys.exit(f"영상을 열 수 없습니다: {VIDEO}\n사용법: python3 ascii_video.py [영상경로]")
fps = cap.get(cv2.CAP_PROP_FPS) or 30
aspect = cap.get(cv2.CAP_PROP_FRAME_WIDTH) / cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
samples, rate = load_audio(VIDEO)
audio = play_audio(samples, rate) if samples is not None else None
sys.stdout.write("\033[?1049h\033[?25l")                  # 별도 화면, 커서 숨김
start, shown, size = time.time(), -1, None
try:
    while True:
        while shown < int((time.time() - start) * fps) - 1:   # 소리보다 밀리면 프레임 건너뛰기
            cap.grab()
            shown += 1
        ok, frame = cap.read()
        if not ok:
            break
        shown += 1

        cols, rows = shutil.get_terminal_size()            # 글자는 세로가 가로의 약 2배
        cols, rows = min(cols, int((rows - 1) * 2 * aspect)), min(rows - 1, int(cols / aspect / 2))
        if (cols, rows) != size:
            size = cols, rows
            sys.stdout.write("\033[2J")
        sys.stdout.write(render(frame, cols, rows))
        sys.stdout.flush()
        time.sleep(max(0, (shown + 1) / fps - (time.time() - start)))
except KeyboardInterrupt:
    pass
finally:
    if audio:
        audio.close()
    sys.stdout.write("\033[0m\033[?25h\033[?1049l")

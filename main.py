import customtkinter as ctk
from tkinter import filedialog, messagebox
import threading
import os
import sys
import time
import re
import subprocess
import platform
import imageio_ffmpeg 
import yt_dlp 

# [진행률 바 로직] 
class FFmpegProgressParser:
    def __init__(self, total_duration):
        self.total_duration = total_duration
        self.progress = 0.0

    def parse_line(self, line):
        time_match = re.search(r'time=(\d{2}):(\d{2}):(\d{2}\.\d{2})', line)
        if time_match and self.total_duration > 0:
            h, m, s = map(float, time_match.groups())
            current_seconds = h * 3600 + m * 60 + s
            self.progress = min(current_seconds / self.total_duration, 0.99)
            return self.progress
        return self.progress

# -----------------------------------------------------------

ctk.set_appearance_mode("Light")
ctk.set_default_color_theme("blue") 

class VibeConverterApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.main_font = "Segoe UI" if os.name == 'nt' else "Apple SD Gothic Neo" 
        self.title_font = self.main_font
        
        self.os_type = platform.system()
        self.ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe() 

        self.title("JIN Encoder Ver 7.7 (Sorted List)")
        self.geometry("600x750") 
        self.configure(fg_color="#ECF0F1") 
        self.resizable(False, False)

        # 변수 초기화
        self.selected_file = None
        self.target_format = "MP4"
        self.format_buttons = {}
        self.gpu_name, self.hw_accel_codec = self.detect_hw_accel()
        
        self.progress_parser = None
        self.is_converting = False
        self.conversion_error = None
        self.output_path = None
        self.start_time = 0
        self.final_file_info = "" 

        self.is_downloading = False
        self.yt_current_prog = 0.0
        self.yt_eta_str = "--:--"
        self.yt_status_text = "준비 완료"

        self.create_widgets()

    def detect_hw_accel(self):
        if self.os_type == "Darwin":
            return "Apple Silicon/Intel (Mac)", "h264_videotoolbox"
        try:
            cmd = 'wmic path win32_VideoController get name'
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, encoding='utf-8', errors='ignore')
            output = result.stdout.upper()
            
            if "NVIDIA" in output: return "NVIDIA GeForce (NVENC)", "h264_nvenc" 
            if "AMD" in output or "RADEON" in output: return "AMD Radeon (AMF)", "h264_amf" 
            if "INTEL" in output or "UHD" in output or "IRIS" in output: return "Intel Graphics (QSV)", "h264_qsv" 
        except: pass
        return "CPU Software (Standard)", "libx264" 

    def get_file_size_str(self, file_path):
        try:
            size_bytes = os.path.getsize(file_path)
            if size_bytes == 0: return "0B"
            size_name = ("B", "KB", "MB", "GB", "TB")
            i = 0; p = size_bytes
            while p >= 1024 and i < len(size_name)-1:
                p /= 1024.0; i += 1
            return f"{p:.2f} {size_name[i]}"
        except: return "Unknown"

    def get_media_info(self, file_path):
        duration = 0; resolution = "정보없음"
        try:
            startupinfo = None
            if os.name == 'nt':
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            cmd = [self.ffmpeg_exe, '-i', file_path]
            result = subprocess.run(cmd, stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding='utf-8', errors='ignore', startupinfo=startupinfo)
            
            match_dur = re.search(r'Duration: (\d{2}):(\d{2}):(\d{2}\.\d{2})', result.stderr)
            if match_dur:
                h, m, s = map(float, match_dur.groups())
                duration = h * 3600 + m * 60 + s
            match_res = re.search(r'Video:.* (\d{3,5})x(\d{3,5})', result.stderr)
            if match_res:
                w, h = match_res.groups()
                resolution = f"{w}x{h}"
        except: pass
        return duration, resolution

    def create_widgets(self):
        # 1. 상단 타이틀 바
        self.header_frame = ctk.CTkFrame(self, fg_color="#FFFFFF", height=60, corner_radius=0)
        self.header_frame.pack(side="top", fill="x")
        
        self.header_label = ctk.CTkLabel(
            self.header_frame, 
            text="JIN Encoder", 
            font=(self.title_font, 24, "bold"), 
            text_color="#2C3E50"
        )
        self.header_label.pack(pady=15) 

        # 2. 메인 탭
        self.tabview = ctk.CTkTabview(self, width=560, height=630, corner_radius=10, fg_color="#ECF0F1", segmented_button_fg_color="#FFFFFF", segmented_button_selected_color="#3498DB")
        self.tabview.pack(pady=10, padx=15, fill="both", expand=True)

        self.tab_convert = self.tabview.add("파일 변환")
        self.tab_youtube = self.tabview.add("유튜브 다운로드")

        self.setup_convert_tab()
        self.setup_youtube_tab()

        # 3. 푸터
        self.footer_label = ctk.CTkLabel(self, text="made by 하늘", font=(self.main_font, 12, "bold"), text_color="#000000")
        self.footer_label.pack(side="bottom", pady=10)

    # =========================================================
    # [탭 1] 파일 변환 UI
    # =========================================================
    def setup_convert_tab(self):
        parent = self.tab_convert
        
        # [섹션 1] 파일 업로드
        self.upload_card = ctk.CTkFrame(parent, fg_color="#FFFFFF", corner_radius=10, border_width=1, border_color="#E0E0E0")
        self.upload_card.pack(pady=(10, 5), padx=5, fill="x")

        self.file_label = ctk.CTkLabel(self.upload_card, text="변환할 파일을 선택해주세요", font=(self.main_font, 14, "bold"), text_color="#555555")
        self.file_label.pack(pady=(15, 5)) 

        self.info_label = ctk.CTkLabel(self.upload_card, text="", font=("Consolas", 12), text_color="#3498DB")
        self.info_label.pack(pady=(0, 5))

        self.btn_frame = ctk.CTkFrame(self.upload_card, fg_color="transparent")
        self.btn_frame.pack(pady=(5, 15))

        self.upload_btn = ctk.CTkButton(self.btn_frame, text="📂 파일 찾기", command=self.select_file, font=(self.main_font, 13, "bold"), fg_color="#2C3E50", width=120, height=35)
        self.upload_btn.pack(side="left", padx=5)

        self.reset_btn = ctk.CTkButton(self.btn_frame, text="초기화", command=self.reset_app, font=(self.main_font, 12), fg_color="#BDC3C7", text_color="white", hover_color="#95A5A6", width=70, height=35)
        self.reset_btn.pack(side="left", padx=5)

        # [섹션 2] 설정 통합
        self.settings_card = ctk.CTkFrame(parent, fg_color="#FFFFFF", corner_radius=10, border_width=1, border_color="#E0E0E0")
        self.settings_card.pack(pady=5, padx=5, fill="both", expand=True)

        self.format_label = ctk.CTkLabel(self.settings_card, text="출력 형식", font=(self.main_font, 13, "bold"), text_color="#2C3E50")
        self.format_label.pack(pady=(15, 5))
        
        self.format_btn_container = ctk.CTkFrame(self.settings_card, fg_color="transparent")
        self.format_btn_container.pack(pady=(0, 10))
        
        formats = ["MP4", "MOV", "AVI", "GIF", "MP3", "WAV"]
        for fmt in formats:
            btn = ctk.CTkButton(self.format_btn_container, text=fmt, width=55, height=28, font=(self.main_font, 11, "bold"), corner_radius=15, command=lambda f=fmt: self.change_format_btn(f))
            btn.pack(side="left", padx=3)
            self.format_buttons[fmt] = btn
        
        ctk.CTkFrame(self.settings_card, height=1, fg_color="#E0E0E0").pack(fill="x", padx=20, pady=5)

        self.options_container = ctk.CTkFrame(self.settings_card, fg_color="transparent")
        self.options_container.pack(pady=5, padx=20, fill="both", expand=True)
        
        # [비디오 설정 프레임]
        self.video_settings_frame = ctk.CTkFrame(self.options_container, fg_color="transparent")
        label_font = (self.main_font, 12, "bold")
        ctk.CTkLabel(self.video_settings_frame, text="해상도", font=label_font, text_color="#555").grid(row=0, column=0, padx=10, pady=8, sticky="w")
        
        # [수정] 해상도 목록 숫자순 정렬 (Low -> High)
        resolution_list = [
            "원본 유지",
            "가로 720px (Custom)",   # 특수 옵션 상단 배치
            "320x240 (4:3)",
            "640x480 (4:3)",
            "1280x720 (16:9)",
            "1280x960 (4:3)",
            "1920x1080 (16:9)",
            "1920x1440 (4:3)",
            "3840x2160 (16:9)",
            "4096x2160 (256:135)"
        ]

        self.res_option = ctk.CTkOptionMenu(
            self.video_settings_frame, 
            values=resolution_list, 
            width=200, height=28
        )
        self.res_option.grid(row=0, column=1, pady=8, sticky="e")
        self.res_option.set("원본 유지")

        ctk.CTkLabel(self.video_settings_frame, text="프레임", font=label_font, text_color="#555").grid(row=1, column=0, padx=10, pady=8, sticky="w")
        self.fps_option = ctk.CTkOptionMenu(self.video_settings_frame, values=["원본 유지", "60", "30", "29.97", "24"], width=200, height=28)
        self.fps_option.grid(row=1, column=1, pady=8, sticky="e")
        self.fps_option.set("원본 유지")

        ctk.CTkLabel(self.video_settings_frame, text="비트율", font=label_font, text_color="#555").grid(row=2, column=0, padx=10, pady=8, sticky="w")
        self.bitrate_entry = ctk.CTkEntry(self.video_settings_frame, placeholder_text="자동 (추천)", width=200, height=28)
        self.bitrate_entry.grid(row=2, column=1, pady=8, sticky="e")

        # [오디오 설정 프레임]
        self.audio_settings_frame = ctk.CTkFrame(self.options_container, fg_color="transparent")
        ctk.CTkLabel(self.audio_settings_frame, text="채널", font=label_font, text_color="#555").grid(row=0, column=0, padx=10, pady=8, sticky="w")
        self.channel_option = ctk.CTkOptionMenu(self.audio_settings_frame, values=["스테레오 (Stereo)", "모노 (Mono)"], width=200)
        self.channel_option.grid(row=0, column=1, pady=8, sticky="e")
        
        ctk.CTkLabel(self.audio_settings_frame, text="비트 깊이", font=label_font, text_color="#555").grid(row=1, column=0, padx=10, pady=8, sticky="w")
        self.bitdepth_option = ctk.CTkOptionMenu(self.audio_settings_frame, values=["16비트", "24비트", "32비트"], width=200)
        self.bitdepth_option.grid(row=1, column=1, pady=8, sticky="e")

        ctk.CTkLabel(self.audio_settings_frame, text="샘플링", font=label_font, text_color="#555").grid(row=2, column=0, padx=10, pady=8, sticky="w")
        self.samplerate_option = ctk.CTkOptionMenu(self.audio_settings_frame, values=["44.1kHz", "48kHz"], width=200)
        self.samplerate_option.grid(row=2, column=1, pady=8, sticky="e")

        self.change_format_btn("MP4") 

        # [섹션 3] 하단 액션 바
        self.action_card = ctk.CTkFrame(parent, fg_color="transparent") 
        self.action_card.pack(pady=10, padx=5, fill="x")

        self.progress_bar = ctk.CTkProgressBar(self.action_card, width=400, height=12)
        self.progress_bar.set(0)
        self.progress_bar.pack(pady=(0, 10))

        self.convert_btn = ctk.CTkButton(self.action_card, text="변환 시작", font=(self.main_font, 15, "bold"), width=300, height=45, fg_color="#3498DB", hover_color="#2980B9", corner_radius=25, command=self.ask_save_location_and_start, state="disabled")
        self.convert_btn.pack()

        self.status_label = ctk.CTkLabel(self.action_card, text="준비 완료", font=(self.main_font, 12), text_color="#7F8C8D")
        self.status_label.pack(pady=(5, 0))

    # =========================================================
    # [탭 2] 유튜브 다운로드 UI
    # =========================================================
    def setup_youtube_tab(self):
        parent = self.tab_youtube
        
        self.yt_card = ctk.CTkFrame(parent, fg_color="#FFFFFF", corner_radius=10, border_width=1, border_color="#E0E0E0")
        self.yt_card.pack(pady=20, padx=10, fill="both", expand=True)

        ctk.CTkLabel(self.yt_card, text="YouTube Downloader", font=(self.main_font, 20, "bold"), text_color="#C0392B").pack(pady=(40, 20))

        self.yt_url_entry = ctk.CTkEntry(self.yt_card, placeholder_text="🔗 유튜브 링크 붙여넣기 (Ctrl+V)", width=350, height=45, font=(self.main_font, 13))
        self.yt_url_entry.pack(pady=10)

        self.yt_option_frame = ctk.CTkFrame(self.yt_card, fg_color="transparent")
        self.yt_option_frame.pack(pady=20)
        
        self.yt_type_var = ctk.StringVar(value="audio")
        self.radio_audio = ctk.CTkRadioButton(self.yt_option_frame, text="오디오 (MP3)", variable=self.yt_type_var, value="audio", font=(self.main_font, 13, "bold"), text_color="#555")
        self.radio_audio.pack(side="left", padx=15)
        self.radio_video = ctk.CTkRadioButton(self.yt_option_frame, text="비디오 (MP4)", variable=self.yt_type_var, value="video", font=(self.main_font, 13, "bold"), text_color="#555")
        self.radio_video.pack(side="left", padx=15)

        self.yt_btn_frame = ctk.CTkFrame(self.yt_card, fg_color="transparent")
        self.yt_btn_frame.pack(pady=30)

        self.yt_download_btn = ctk.CTkButton(self.yt_btn_frame, text="다운로드", font=(self.main_font, 15, "bold"), width=140, height=45, fg_color="#E74C3C", hover_color="#C0392B", corner_radius=25, command=self.start_youtube_download)
        self.yt_download_btn.pack(side="left", padx=5)

        self.yt_reset_btn = ctk.CTkButton(self.yt_btn_frame, text="초기화", font=(self.main_font, 13), width=80, height=45, fg_color="#BDC3C7", hover_color="#95A5A6", corner_radius=25, command=self.reset_youtube_tab)
        self.yt_reset_btn.pack(side="left", padx=5)

        self.yt_progress_bar = ctk.CTkProgressBar(self.yt_card, width=300, height=10, progress_color="#E74C3C")
        self.yt_progress_bar.set(0)
        self.yt_progress_bar.pack(pady=(10, 5))

        self.yt_status_label = ctk.CTkLabel(self.yt_card, text="링크 입력 후 버튼을 눌러주세요", font=(self.main_font, 12), text_color="#95A5A6")
        self.yt_status_label.pack(pady=5)

    # ------------------ [기능 함수들] ------------------
    def select_file(self):
        filename = filedialog.askopenfilename(filetypes=[("Media Files", "*.mp4;*.mov;*.avi;*.mkv;*.wmv;*.mp3;*.wav;*.m4a"), ("All Files", "*.*")])
        if filename:
            self.selected_file = filename
            duration, resolution = self.get_media_info(filename)
            size_str = self.get_file_size_str(filename)
            total_sec = int(duration)
            min_val, sec_val = divmod(total_sec, 60)
            dur_str = f"{min_val}분 {sec_val}초" if min_val > 0 else f"{sec_val}초"
            
            self.file_label.configure(text=f"📄 {os.path.basename(filename)}", text_color="#2C3E50")
            self.info_label.configure(text=f"📁 {size_str}  |  🎬 {resolution}  |  ⏱ {dur_str}")
            self.convert_btn.configure(state="normal")
            self.status_label.configure(text="설정 후 변환을 시작하세요", text_color="#3498DB")

    def reset_app(self):
        self.selected_file = None
        self.file_label.configure(text="변환할 파일을 선택해주세요", text_color="#555555")
        self.info_label.configure(text="")
        self.convert_btn.configure(state="disabled")
        self.status_label.configure(text="준비 완료")
        self.progress_bar.set(0)

    def reset_youtube_tab(self):
        self.yt_url_entry.delete(0, 'end') 
        self.yt_progress_bar.set(0) 
        self.yt_status_label.configure(text="링크 입력 후 버튼을 눌러주세요", text_color="#95A5A6")
        self.yt_type_var.set("audio") 
        self.yt_download_btn.configure(state="normal", text="다운로드")
        self.is_downloading = False

    def change_format_btn(self, selected_fmt):
        self.target_format = selected_fmt
        for fmt, btn in self.format_buttons.items():
            if fmt == selected_fmt: btn.configure(fg_color="#2C3E50", hover_color="#34495E") 
            else: btn.configure(fg_color="#BDC3C7", hover_color="#95A5A6") 

        if self.target_format in ["MP4", "MOV", "AVI", "GIF"]:
            self.audio_settings_frame.pack_forget()
            self.video_settings_frame.pack()
        elif self.target_format in ["MP3", "WAV"]:
            self.video_settings_frame.pack_forget()
            self.audio_settings_frame.pack()

    def ask_save_location_and_start(self):
        if not self.selected_file: return
        file_name = os.path.basename(self.selected_file)
        name_without_ext = os.path.splitext(file_name)[0]
        save_path = filedialog.asksaveasfilename(initialfile=f"{name_without_ext}_new.{self.target_format.lower()}", defaultextension=f".{self.target_format.lower()}", filetypes=[(f"{self.target_format} 파일", f"*.{self.target_format.lower()}")])
        
        if save_path:
            options = {
                "format": self.target_format, "res": self.res_option.get(), "fps": self.fps_option.get(),
                "bitrate": self.bitrate_entry.get(), "channel": self.channel_option.get(),
                "samplerate": self.samplerate_option.get(), "bitdepth": self.bitdepth_option.get()
            }
            dur, _ = self.get_media_info(self.selected_file)
            self.progress_parser = FFmpegProgressParser(dur)
            self.is_converting = True
            self.output_path = save_path
            self.start_time = time.time()
            self.progress_bar.set(0)
            self.convert_btn.configure(state="disabled", text="변환 중...")
            self.status_label.configure(text="🚀 변환 시작...", text_color="#E67E22")
            threading.Thread(target=self.run_ffmpeg_engine, args=(save_path, options)).start()
            self.monitor_progress()

    def monitor_progress(self):
        if self.is_converting:
            prog = self.progress_parser.progress
            self.progress_bar.set(prog)
            elapsed_sec = int(time.time() - self.start_time)
            remaining_str = "--:--"
            if prog > 0.01: 
                total_estimated = elapsed_sec / prog
                remaining_sec = int(total_estimated - elapsed_sec)
                if remaining_sec < 0: remaining_sec = 0
                rm, rs = divmod(remaining_sec, 60)
                remaining_str = f"{rm:02d}:{rs:02d}"
            self.status_label.configure(text=f"🚀 {int(prog*100)}% (남은 시간: {remaining_str})", text_color="#E67E22")
            self.after(200, self.monitor_progress)
        else:
            if not self.conversion_error:
                self.progress_bar.set(1.0)
                self.convert_btn.configure(state="normal", text="변환 시작")
                
                messagebox.showinfo("성공", f"변환이 완료되었습니다!\n\n[결과 파일 정보]\n{self.final_file_info}")
            else:
                self.convert_btn.configure(state="normal", text="변환 시작")
                self.status_label.configure(text="❌ 에러", text_color="#C0392B")
                messagebox.showerror("실패", self.conversion_error)

    def _exec_ffmpeg_cmd(self, cmd):
        startupinfo = None
        if os.name == 'nt':
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, encoding='utf-8', errors='ignore', startupinfo=startupinfo)
        while True:
            line = process.stderr.readline()
            if not line and process.poll() is not None: break
            if line: self.progress_parser.parse_line(line) 
        if process.returncode != 0: raise Exception("FFmpeg failed")

    def run_ffmpeg_engine(self, output_path, options):
        try:
            cmd = [self.ffmpeg_exe, '-hwaccel', 'auto', '-y', '-i', self.selected_file]
            
            cpu_count = os.cpu_count() or 4
            threads = int(cpu_count * 0.75) 
            if threads < 1: threads = 1
            cmd.extend(['-threads', str(threads)])

            if options['format'] in ["MP4", "MOV", "AVI"]:
                cmd.extend(['-c:v', self.hw_accel_codec])
                cmd.extend(['-g', '60', '-keyint_min', '60', '-sc_threshold', '0'])

                if "nvenc" in self.hw_accel_codec: cmd.extend(['-preset', 'p6']) 
                else: cmd.extend(['-preset', 'slow'])
                
                res_val = options['res']
                
                if "가로 720" in res_val: 
                    cmd.extend(['-vf', "scale=720:-2"]) 
                elif "원본" in res_val:
                    pass 
                else:
                    match = re.search(r'(\d+)x(\d+)', res_val)
                    if match:
                        w, h = match.groups()
                        cmd.extend(['-vf', f"scale={w}:{h}"]) 

                if "원본" not in options['fps'] and "Original" not in options['fps']: cmd.extend(['-r', options['fps']])
                
                if options['bitrate'].strip():
                    clean_br = re.sub(r'[^0-9]', '', options['bitrate'])
                    if clean_br: 
                        br_val = int(clean_br)
                        cmd.extend(['-b:v', f"{br_val}k", '-maxrate', f"{int(br_val * 2)}k", '-bufsize', f"{int(br_val * 4)}k"])
                else:
                    if "nvenc" in self.hw_accel_codec: cmd.extend(['-cq', '19']) 
                    elif "libx264" in self.hw_accel_codec: cmd.extend(['-crf', '18']) 
                
                cmd.extend(['-c:a', 'aac', '-b:a', '192k'])

            elif options['format'] in ["MP3", "WAV"]:
                cmd.append('-vn')
                ch = 1 if "모노" in options['channel'] else 2
                cmd.extend(['-ac', str(ch)])
                sr = "44100" if "44.1" in options['samplerate'] else "48000"
                cmd.extend(['-ar', sr])
                if options['format'] == "MP3": cmd.extend(['-f', 'mp3'])
                else: cmd.extend(['-f', 'wav']) 
            elif options['format'] == "GIF":
                cmd.extend(['-vf', "scale=-2:360,split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse", '-r', '10'])
            
            cmd.append(output_path)
            self._exec_ffmpeg_cmd(cmd)

            dur_sec, res_str = self.get_media_info(output_path)
            size_str = self.get_file_size_str(output_path)
            d_min, d_sec = divmod(int(dur_sec), 60)
            time_str = f"{d_min}분 {d_sec}초" if d_min > 0 else f"{d_sec}초"

            self.final_file_info = f"크기: {size_str}\n해상도: {res_str}\n시간: {time_str}"

        except Exception as e:
            print(f"GPU Encoding failed ({e}), switching fallback...")
            try:
                cmd = [self.ffmpeg_exe, '-y', '-i', self.selected_file]
                cmd.extend(['-threads', str(threads)])
                if options['format'] in ["MP4", "MOV", "AVI"]:
                    cmd.extend(['-c:v', 'libx264', '-preset', 'slow'])
                    cmd.extend(['-g', '60']) 
                    
                    if options['bitrate'].strip():
                        clean_br = re.sub(r'[^0-9]', '', options['bitrate'])
                        if clean_br:
                            br_val = int(clean_br)
                            cmd.extend(['-b:v', f"{br_val}k"])
                    else: cmd.extend(['-crf', '18']) 
                    
                    res_val = options['res']
                    # Fallback 모드 해상도 로직
                    if "가로 720" in res_val:
                        cmd.extend(['-vf', "scale=720:-2"])
                    elif "원본" in res_val:
                        pass
                    else:
                        match = re.search(r'(\d+)x(\d+)', res_val)
                        if match:
                            w, h = match.groups()
                            cmd.extend(['-vf', f"scale={w}:{h}"])

                    cmd.extend(['-c:a', 'aac'])
                elif options['format'] not in ["MP4", "MOV", "AVI"]:
                     raise Exception("Audio/GIF conversion failed")
                cmd.append(output_path)
                self._exec_ffmpeg_cmd(cmd)
                
                dur_sec, res_str = self.get_media_info(output_path)
                size_str = self.get_file_size_str(output_path)
                d_min, d_sec = divmod(int(dur_sec), 60)
                time_str = f"{d_min}분 {d_sec}초" if d_min > 0 else f"{d_sec}초"
                self.final_file_info = f"크기: {size_str}\n해상도: {res_str}\n시간: {time_str}"

            except Exception as e2:
                self.conversion_error = str(e2)
        finally:
            self.is_converting = False

    def start_youtube_download(self):
        url = self.yt_url_entry.get().strip()
        if not url:
            messagebox.showwarning("경고", "유튜브 링크를 입력해주세요!")
            return
        download_type = self.yt_type_var.get()
        ext = "mp3" if download_type == "audio" else "mp4"
        
        save_path = filedialog.asksaveasfilename(title="저장할 파일명 설정", defaultextension=f".{ext}", filetypes=[(f"{ext.upper()} 파일", f"*.{ext}")])
        if not save_path: return

        base_path, _ = os.path.splitext(save_path)

        self.is_downloading = True
        self.yt_download_btn.configure(state="disabled", text="다운로드 중...")
        self.yt_status_label.configure(text="⏳ 정보를 가져오는 중...", text_color="#E67E22")
        self.yt_progress_bar.set(0)
        
        self.monitor_youtube_progress() 
        threading.Thread(target=self.run_yt_dlp, args=(url, base_path, download_type)).start()

    def yt_progress_hook(self, d):
        if d['status'] == 'downloading':
            try:
                total = d.get('total_bytes') or d.get('total_bytes_estimate')
                downloaded = d.get('downloaded_bytes', 0)
                if total:
                    self.yt_current_prog = downloaded / total
                
                eta = d.get('eta', 0)
                if eta:
                    m, s = divmod(eta, 60)
                    self.yt_eta_str = f"{m:02d}:{s:02d}"
                
                raw_percent = d.get('_percent_str', '0%')
                clean_percent = re.sub(r'\x1b\[[0-9;]*m', '', raw_percent)
                self.yt_status_text = f"⬇ {clean_percent} (남은 시간: {self.yt_eta_str})"
                
            except: pass
        elif d['status'] == 'finished':
            self.yt_status_text = "🔄 변환 및 마무리 중... (잠시만 기다리세요)"
            self.yt_current_prog = 1.0

    def monitor_youtube_progress(self):
        if self.is_downloading:
            self.yt_progress_bar.set(self.yt_current_prog)
            self.yt_status_label.configure(text=self.yt_status_text)
            self.after(100, self.monitor_youtube_progress) 

    def run_yt_dlp(self, url, save_path_base, dtype):
        try:
            ydl_opts = {
                'ffmpeg_location': self.ffmpeg_exe, 
                'outtmpl': f"{save_path_base}.%(ext)s", 
                'progress_hooks': [self.yt_progress_hook], 
                'noplaylist': True,
            }
            if dtype == 'audio':
                ydl_opts.update({
                    'format': 'bestaudio/best',
                    'postprocessors': [{
                        'key': 'FFmpegExtractAudio',
                        'preferredcodec': 'mp3',
                        'preferredquality': '192',
                    }],
                })
            else:
                ydl_opts.update({
                    'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best',
                })
            
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
            
            self.yt_status_label.configure(text="✅ 다운로드 완료!", text_color="#27AE60")
            messagebox.showinfo("성공", "다운로드가 완료되었습니다!")
        except Exception as e:
            self.yt_status_label.configure(text="❌ 실패", text_color="#C0392B")
            messagebox.showerror("에러", f"다운로드 실패:\n{str(e)}")
        finally:
            self.is_downloading = False
            self.yt_download_btn.configure(state="normal", text="다운로드")
            self.yt_progress_bar.set(0)
            self.yt_current_prog = 0
            self.yt_eta_str = "--:--"

if __name__ == "__main__":
    app = VibeConverterApp()
    app.mainloop()
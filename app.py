import streamlit as st
import os
import shutil
import tempfile
import subprocess
import concurrent.futures

st.set_page_config(page_title="AI Audio Splitter", layout="centered", page_icon="🎵")

st.title("🎵 AI Audio Splitter")
st.markdown("""
Ứng dụng tách lời hát (Vocals) và nhạc nền (Instrumental/Bass/Drums/Other) từ file âm thanh hoặc video bằng AI (**Demucs**).
Hỗ trợ các định dạng: `.mp3`, `.wav`, `.mp4`.
Có thể tải lên tối đa **3 file** cùng lúc để xử lý đồng thời!
""")

uploaded_files = st.file_uploader("Kéo thả hoặc chọn file media của bạn (tối đa 3 file)", type=["mp3", "wav", "mp4"], accept_multiple_files=True)

def cleanup_temp_dir(dir_path):
    """Xóa thư mục tạm."""
    if os.path.exists(dir_path):
        try:
            shutil.rmtree(dir_path)
        except Exception as e:
            st.warning(f"Không thể xóa thư mục tạm: {e}")

# Session state để lưu kết quả xử lý đa file
if "processed_results" not in st.session_state:
    st.session_state.processed_results = {}
if "uploaded_file_names" not in st.session_state:
    st.session_state.uploaded_file_names = set()

if uploaded_files:
    # Lấy danh sách tên file hiện tại
    current_names = {f.name for f in uploaded_files}
    
    # Nếu danh sách file upload khác với danh sách cũ, reset kết quả
    if current_names != st.session_state.uploaded_file_names:
        st.session_state.uploaded_file_names = current_names
        st.session_state.processed_results = {}
        
    if len(uploaded_files) > 3:
        st.warning("Bạn đã tải lên nhiều hơn 3 file. Hệ thống sẽ chỉ xử lý 3 file đầu tiên để đảm bảo hiệu suất.")
        files_to_process = uploaded_files[:3]
    else:
        files_to_process = uploaded_files

    st.markdown("### Xem trước (Preview)")
    for f in files_to_process:
        with st.expander(f"Xem trước: {f.name}"):
            file_ext = f.name.split('.')[-1].lower()
            if file_ext == 'mp4':
                st.video(f)
            else:
                st.audio(f)
        
    if st.button("🚀 Bắt đầu tách âm thanh tất cả", type="primary"):
        st.session_state.processed_results = {} # Quét sạch kết quả cũ cho lượt chạy mới
        
        # Hàm xử lý cho 1 file
        def process_audio_file(uploaded_file):
            temp_dir = tempfile.mkdtemp()
            result_data = {"name": uploaded_file.name, "instrumental": None, "vocals": None, "error": None, "temp_dir": temp_dir}
            try:
                file_ext = uploaded_file.name.split('.')[-1].lower()
                input_path = os.path.join(temp_dir, uploaded_file.name)
                
                with open(input_path, "wb") as f_out:
                    f_out.write(uploaded_file.getbuffer())
                    
                wav_path = os.path.join(temp_dir, "input_audio.wav")
                output_dir = os.path.join(temp_dir, "demucs_output")
                os.makedirs(output_dir, exist_ok=True)
                
                # Bước 1: FFMPEG
                ffmpeg_cmd = [
                    "ffmpeg", "-y", "-i", input_path,
                    "-ar", "44100", "-ac", "2", wav_path
                ]
                subprocess.run(ffmpeg_cmd, capture_output=True, check=True)
                
                # Bước 2: Demucs (với j=1 để tránh chia quá nhỏ khi multithreading quá nhiều file)
                cmd = [
                    "demucs",
                    "-j", "1",
                    "--mp3",
                    "--two-stems=vocals",
                    "-o", output_dir,
                    wav_path
                ]
                proc = subprocess.run(cmd, capture_output=True, text=True)
                if proc.returncode != 0:
                    result_data["error"] = proc.stderr
                    return result_data
                    
                demucs_result_dir = os.path.join(output_dir, "htdemucs", "input_audio")
                vocals_path = os.path.join(demucs_result_dir, "vocals.mp3")
                instrumental_path = os.path.join(demucs_result_dir, "no_vocals.mp3")
                
                if os.path.exists(instrumental_path):
                    with open(instrumental_path, "rb") as file:
                        result_data["instrumental"] = file.read()
                if os.path.exists(vocals_path):
                    with open(vocals_path, "rb") as file:
                        result_data["vocals"] = file.read()
                        
            except Exception as e:
                result_data["error"] = str(e)
            
            return result_data

        with st.spinner("🤖 Hệ thống đang tách âm thanh cho các file. Vui lòng chờ..."):
            # Chạy đa luồng bằng ThreadPoolExecutor với tối đa 3 tiến trình
            with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
                futures = {executor.submit(process_audio_file, f): f for f in files_to_process}
                for future in concurrent.futures.as_completed(futures):
                    res = future.result()
                    if res["error"]:
                        st.error(f"❌ Lỗi khi xử lý file {res['name']}:")
                        st.code(res["error"], language="bash")
                    else:
                        st.success(f"✅ Đã tách thành công: {res['name']}")
                    
                    if res["instrumental"] or res["vocals"]:
                        st.session_state.processed_results[res["name"]] = res
                        
                    # Dọn dẹp thư mục tạm của thread này
                    cleanup_temp_dir(res["temp_dir"])
            st.balloons()

    # KHU VỰC HIỂN THỊ KẾT QUẢ ĐÃ LƯU TRONG SESSION
    if st.session_state.processed_results:
        st.markdown("---")
        st.markdown("## 🎧 KẾT QUẢ TÁCH ÂM:")
        
        for file_name, data in st.session_state.processed_results.items():
            with st.expander(f"Kết quả cho: {file_name}", expanded=True):
                col1, col2 = st.columns(2)
                base_name = os.path.splitext(file_name)[0]
                
                with col1:
                    if data["instrumental"]:
                        st.subheader("🎸 Nhạc nền (Instrumental)")
                        st.audio(data["instrumental"], format="audio/mpeg")
                        st.download_button(
                            label="⬇️ Tải Nhạc nền",
                            data=data["instrumental"],
                            file_name=f"{base_name}_instrumental.mp3",
                            mime="audio/mpeg",
                            key=f"download_inst_{file_name}",
                            use_container_width=True
                        )
                
                with col2:
                    if data["vocals"]:
                        st.subheader("🎤 Lời hát (Vocals)")
                        st.audio(data["vocals"], format="audio/mpeg")
                        st.download_button(
                            label="⬇️ Tải Lời hát",
                            data=data["vocals"],
                            file_name=f"{base_name}_vocals.mp3",
                            mime="audio/mpeg",
                            key=f"download_voc_{file_name}",
                            use_container_width=True
                        )

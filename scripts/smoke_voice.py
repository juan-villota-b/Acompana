"""Round-trip smoke test: local Piper speech -> local Vosk recognition."""
import subprocess

from app.voice import PiperService, VoskService


def main():
    piper = PiperService()
    vosk = VoskService()
    phrase = "reconoce un billete de veinte mil pesos"
    wav = piper.synthesize(phrase)
    pcm = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", "pipe:0", "-ac", "1", "-ar", "16000", "-f", "s16le", "pipe:1"],
        input=wav,
        stdout=subprocess.PIPE,
        check=True,
    ).stdout
    recognizer = vosk.recognizer()
    for offset in range(0, len(pcm), 4000):
        recognizer.AcceptWaveform(pcm[offset : offset + 4000])
    heard = vosk.text(recognizer.FinalResult())
    print(f"Piper: {phrase}\nVosk:  {heard}")
    if "billete de veinte mil pesos" not in heard:
        raise SystemExit("Voice round-trip did not preserve the Spanish amount")


if __name__ == "__main__":
    main()

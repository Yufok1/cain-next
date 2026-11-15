using System;
using System.Speech.Synthesis;
using System.Text;

internal static class WindowsSpeech {
    private static int Main() {
        Console.InputEncoding = new UTF8Encoding(false);
        int rate;
        if (!int.TryParse(Console.ReadLine(), out rate) || rate < -5 || rate > 5) {
            return 2;
        }

        bool reportProgress = Console.ReadLine() == "1";
        string text = Console.In.ReadToEnd();
        using (var voice = new SpeechSynthesizer()) {
            voice.Rate = rate;
            if (reportProgress) {
                voice.SpeakProgress += (sender, word) => {
                    Console.WriteLine("{0},{1}", word.CharacterPosition, word.CharacterCount);
                    Console.Out.Flush();
                };
            }
            voice.Speak(text);
        }
        return 0;
    }
}

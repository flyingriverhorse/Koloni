# Voice

You can talk with the Orchestrator: you say it, it is sent, and the answer is read to you. Two speech models on your
computer do both, in Turkish and English. No sound and no word goes to a speech service.

!!! tip "Use a headset"
    With loudspeakers the microphone also hears KOLONİ's own voice. KOLONİ leaves out what it takes for its own voice,
    but it can be wrong: it may miss a word of yours, or put a sentence into the box for you to send yourself.
    With headphones, or a headset with a microphone, you can cut in at any time.

## Before the first time

1. Press **Talk** beside the message box. While the models are not on your computer, a window opens that downloads them.
2. Press **Download both**.
3. Press **Talk** again. The browser asks once whether the page may use the microphone. It gives it only to a page on this
   computer or over https.
4. In Settings › **Voice** press **Try the microphone** and say a sentence. A bar shows how loud you are, and the words
   appear as they are written down.

- **Reads aloud** (Supertonic 3, licence OpenRAIL-M), for Talk and reading answers: 129 MB to download, 145 MB on disk.
- **Writes down what you say** (Whisper turbo, licence MIT, with the Silero voice detector), for Talk and Dictate:
  0.6 GB to download, 1.0 GB on disk.

The files come from GitHub (`k2-fsa/sherpa-onnx`), are checked, and are kept in KOLONİ's own data folder. **Cancel** stops a
download, **Try again** starts it from the beginning, and **Remove** in Settings › **Voice** takes a part off the disk.

## Talk

Press **Talk** and speak. A line over the message box says what it does now and what it heard, with **Mute** and
**End**.

![A talk at work: over the message box a line says "Hearing you" and what it heard so far, "Is delivery free when the cart holds", with Mute and End](../images/voice-talk.png)

*A talk at work, in the middle of a sentence.*

- **Your words are sent when you pause** for a second and a half. They stand in the chat as a message marked **Spoken**.
  In the middle of a sentence it waits 4 seconds. **Send**, or Enter with nothing in the box, sends them at once.
- **The answer is read to you** when it is ready, also with Auto-read off.
- **While an answer is being made**, what you say goes into that work, as **Send now** does. If the Orchestrator asked you
  something, it is your answer. The question itself is not read aloud.
- **Talk over the reading to stop it.** It stops a second or two into your words. A word to stop does it at once.
  Other words over in less than a second ("Evet") do not stop it, and are put into the box.

### Words that are orders { #words-that-are-orders }

Said **alone**, these are not sent. In a sentence they are words like any other.

| You say | It does |
|---|---|
| "**Dur**", "**Durdur**", "**Yeter**", "**İptal**", "**Stop**", "**Enough**", "**Cancel**" | Stops the reading and the answer, as **Stop** does |
| "**Bekle**", "**Sus**", "**Wait**" | Stops the reading only. The work goes on |
| "**Sesi kapat**", "**Stop listening**" | Ends the talk |

While a question of the Orchestrator's waits, a word to stop is your answer to it ("Shall I go on?" - "Stop."), and
nothing is stopped. Press **Stop** to stop the work itself.

??? note "More about a talk"
    - The words in the line may still change: they are written down again together with what you add.
    - If half a sentence was sent, the Orchestrator leaves it unanswered. The chat says **Go on: waiting for the rest**,
      and its next answer covers both. That is the model's judgement: now and then it answers half a sentence. If you had
      said it all, say so.
    - If you go on talking after your words were sent, an answer that is ready does not begin to be read over you. The
      next answer covers both, and the first stays in the chat to read.
    - If a noise stopped the reading for a moment, it goes on from there. It does not where KOLONİ has heard its own
      voice from the speakers in this talk.
    - What may be your voice or KOLONİ's is put into the box and not sent. Send it if you said it.
    - A message that could not go (over the month's budget, say) is put into the box with the reason, and the talk ends.
      What you had written in the box stays.
    - **End** closes the microphone at once. What you said before it is still written down and sent; its answer is not
      read to you. The line stays until the last of it is sent. Press **End** again not to wait: words not sent yet
      are then put into the box.
    - Opening another chat ends the talk, and puts words that had not gone into the box. One page listens at a time: Talk or
      Dictate in another page takes it over.
    - The Orchestrator is told that a message was spoken, so that it can ask back about a name or a number.

### Asking for a push aloud { #asking-for-a-push-aloud }

A spoken message is your own word, so you can ask for a [push](permissions.md#two-keys-for-a-push) with it. The model
that reads whether you asked is told that it was said aloud.

What was heard **while KOLONİ reads aloud**, in any tab of this browser, may hold its own voice. It counts as pasted and
never allows a push. KOLONİ does not know of a reading in another browser or on another device: that voice would count as
yours.

## Dictating

**Dictate** writes what you say into the message box where the cursor is. Nothing is sent. Press it again to stop. Typing
or opening another chat stops it too.

## Reading answers aloud

- **Read aloud**, under an answer, reads all of it. **Stop reading** stops. Code is not read out: it is said to be there.
- **Auto-read**, in the message box's row, reads each answer as it comes.
- **What is read**, in Settings › **Voice**, says how much Auto-read and Talk read:
    - **A summary**: what the Orchestrator adds to be said, when the work ends. It stands under the answer. If it added
      nothing, the first two sentences are read.
    - **The whole answer**: sentence by sentence, as it is written. What a plan holds under **Details** is not read.

Typing, sending a message and **Stop** end the reading.

## Settings

In Settings › **Voice**. The models and **Written down by** are for every browser. The rest is this browser's, for every
chat. **Written down by** and **How the Orchestrator speaks** are under **Rarely needed**.

| Setting | What it does |
|---|---|
| **Written down by** | **Automatic**, **Graphics card** or **Processor** ([below](#on-the-graphics-card)) |
| **What is read** | **A summary** or **The whole answer** |
| **Microphone** | Which one listens. **Try the microphone** tests it: nothing is sent or kept. It ends a talk that is on, and stops by itself after 15 seconds without a word |
| **Voice** and **Rate** | Twenty-two voices: the model's own ten, and twelve that are each half and half of two of them (**Voice 11 (1 and 2)**). A sample is read when you choose one; **Listen** reads it again |
| **Let me interrupt while it reads** | On: any words of yours cut in. Off: only the words to stop do, and nothing else you say over the reading is heard. Turn it off if you use loudspeakers |
| **When you pause, it waits** | **Short, 0.8 s**, **Normal, 1.5 s** or **Long, 2.5 s**, then your words are sent. In the middle of a sentence it is always 4 seconds. Words to stop act sooner. It is for Talk only |
| **How the Orchestrator speaks** | Up to 300 characters, such as "short and friendly". Sent with your message when a summary is to be read |

## On the graphics card

The graphics card can write down what you say in place of the processor. On ten recordings of one voice an NVIDIA RTX 5070
Ti took 0.1 seconds a sentence and got 9 % of the words wrong. The processor took 1.3 seconds and got 15 % wrong.

It works on Windows (x64) and on Macs with Apple silicon and macOS 13.3 or newer. **It was tried on Windows only**: the macOS
part is built and checked by GitHub, and not yet tried on a Mac. On Linux and on Intel Macs the processor writes.

1. In Settings › **Voice** press **Download** at **Writes down on the graphics card** (about 0.6 GB). It never downloads
   by itself. Keep **Writes down what you say** too: it is needed to find where you speak, and it goes on where the card
   cannot.
2. Choose **Written down by**:
    - **Automatic**: an NVIDIA card on Windows, the Mac's own on Apple silicon, once the download is here. Else the
      processor.
    - **Graphics card**: any card the library can use, an AMD or Intel one too.
    - **Processor**: never the card.

The line under it names the card at work, or says why the processor writes.

**If you change this while you speak**, the sentence you are saying is lost. KOLONİ says so: "The speech process ended
and is started again: say that once more."

??? note "Memory, and when the card fails"
    - The model takes some 850 MB of the card's memory, from the start of a talk until five minutes after the last word
      heard or read.
    - If the card fails at a sentence, the processor writes that same sentence down and goes on. The card is tried again
      after those five minutes.
    - If the speech process ended while the card was at work, the processor writes until you press **Try the graphics
      card again**, choose again, or restart KOLONİ.
    - The downloads come from Hugging Face (`ggerganov/whisper.cpp`) and from KOLONİ's own page on GitHub.
    - If KOLONİ's Python on a Mac was made for Intel (under Rosetta), the processor writes.
    - Reading aloud always runs on the processor.

## When something is wrong

| What happens | What to do |
|---|---|
| "Nothing comes from this microphone" | The browser often takes another device than the one you speak into. Choose yours in the list beside the words. KOLONİ never changes it by itself |
| KOLONİ hears itself | Use a headset, turn the speakers down, or turn off **Let me interrupt while it reads** |
| "Stop" does nothing while it reads | The text being read holds the word "Stop", so yours is taken for the reading. Say "Dur", or press **Stop** |
| The first words take long | The models are being opened. You can talk already; it catches up |
| A word is written wrong | Names and short words are misheard most. Say it again in a sentence, or type it |
| "The speech process ended and is started again: say that once more." | Say your last sentence again |
| "The speech model does not answer" | It took more than 30 seconds for one thing you said, and the talk ended. Press **Talk** again |
| "What runs the voice models … is not installed" | Run KOLONİ's update, then open the page again |

## Privacy

KOLONİ keeps no sound, and writes no word you said into its log. Your spoken message is a message like any other: it goes
to the model provider you chose for the Orchestrator. Voice reaches the internet only to download the models
([Data and privacy](../security/privacy.md#what-leaves-your-machine)).

# ComfyUI-DialogueTTS

**Speaker-tagged dialogue JSON を、キャラクターごとの音声で一括TTS化する ComfyUI カスタムノードです。**

## English Summary

ComfyUI-DialogueTTS is a ComfyUI custom node package for turning speaker-tagged dialogue JSON into multi-character TTS audio.
It provides IrodoriTTS-v2 and Irodori-TTS v5 backends, each with a dialogue node that assigns separate reference voices to speakers A and B, generates each utterance in order, and combines the result into one audio track.

バックエンドは **IrodoriTTS-v2** と **Irodori-TTS v5** の2つで、中心ノードは
`IrodoriTTS-v2 Dialogue TTS` と `IrodoriTTS-v5 Dialogue TTS` です。
`dialogue_segments_json` を受け取り、話者A/Bごとに参照音声を切り替えながら発話順にTTS生成し、
最後に1本の会話音声として結合します。

共通の使い方は [Dialogue TTS](#dialogue-tts)、モデルごとの説明は
[Irodori-TTS v5](#irodori-tts-v5) と [Irodori-TTS v2](#irodori-tts-v2) を参照してください。

```text
dialogue_segments_json
  -> speaker A: 話者Aの声
  -> speaker B: 話者Bの声
  -> IrodoriTTS-v2 / v5 Dialogue TTS
  -> combined_audio
```

このリポジトリは当初、jupo-ai氏の ComfyUI_IrodoriTTS_Wrapper が IrodoriTTS-v2 に未対応だった時期に
作成した非公式 v2 fork でした。元のリポジトリは現在公開されていません。

本リポジトリでは、通常のIrodoriTTS-v2 wrapper機能に加えて、**LLM同士の会話や手書き台本を2キャラクター音声に変換する**
Dialogue TTS ワークフローを主目的として提供します。
将来的には、同じ `dialogue_segments_json` を入力契約として、他のTTSバックエンドにも拡張できる構成を目指しています。

## What It Does

- `dialogue_segments_json` 形式の会話台本を読み込む
- `speaker == A` と `speaker == B` に別々の参照音声を割り当てる
- 各発話を順番にIrodori-TTS（v2 または v5）で生成する
- 発話間に無音を挿入する
- 発話の端に短いフェードを入れてクリックノイズを抑える
- すべての発話を1本の `AUDIO` に結合する
- 各発話の開始/終了秒数を `dialogue_timing_json` として出力する

想定する使い方:

```text
ComfyUI-LLM-Session / LLM Dialogue Cycle
  -> transcript_text

ComfyUI-ScriptFlow / MultiOutputScript
  -> dialogue_segments_json

IrodoriTTS-v2 / v5 Dialogue TTS
  -> combined_audio
```

## Sample Workflow

LLM同士の会話生成から2キャラクターTTSまでをつなぐサンプルワークフローを同梱しています。

- v5: [examples/ModelChatSample_v5.json](examples/ModelChatSample_v5.json)
- v2: [examples/ModelChatSample.json](examples/ModelChatSample.json)（下の画像）

![ModelChatSample workflow](examples/ModelChatSample.png)

どちらのサンプルも、次の流れを確認するためのものです。

```text
LLM Dialogue Cycle (Simple)
  -> transcript_text
  -> MultiOutputScript
  -> dialogue_segments_json
  -> IrodoriTTS-v2 / v5 Dialogue TTS
  -> SaveAudioMP3
```

主に使用している関連ノード:

- `ComfyUI-LLM-Session`: `LLM Dialogue Cycle (Simple)`
- `ComfyUI-ScriptFlow`: `MultiOutputScript`
- `ComfyUI-DialogueTTS`: `Model Loader`, `Voice`（v2 では `Reference Audio`）, `Dialogue TTS`
- 通知、テキスト保存、音声保存系の補助ノード

使い方:

1. ComfyUIで、使うモデルのサンプルを読み込みます。
2. `LLM Dialogue Cycle (Simple)` の `modelA` / `modelB` とプロンプトを環境に合わせて設定します。
3. `Model Loader` で checkpoint を選択します。
4. 2つの `Voice`（v2 では `Reference Audio`）に、キャラクターA/B用の参照音声を設定します。
5. 保存先やファイル名を必要に応じて調整します。
6. キューを実行すると、会話ログ、`dialogue_segments_json`、結合済み会話音声が生成されます。

`MultiOutputScript` では、LLMの出力から `「...」` の中だけをTTS台本として抽出する想定です。
地の文や心情描写をLLMに出させつつ、読み上げはセリフだけにしたい場合に便利です。

## Dialogue TTS

`IrodoriTTS-v5 Dialogue TTS` と `IrodoriTTS-v2 Dialogue TTS` は、同じ会話台本JSONを受け取り、
同じ形式で出力します。違いは、つなぐノードと、モデルごとの設定です。

| | v5 | v2 |
| --- | --- | --- |
| モデル | `IrodoriTTS-v5 Model Loader` | `IrodoriTTS-v2 Model Loader` |
| 話者の声 | `IrodoriTTS-v5 Voice` を `voice_a` / `voice_b` へ | `IrodoriTTS-v2 Reference Audio` を `ref_audio_config_a` / `ref_audio_config_b` へ |
| 声の指定 | 参照音声、または文章 | 参照音声 |
| 話し方の指定 | 文章とテキスト内のタグ | テキスト内の絵文字 |

v2 と v5 のノードは、モデルや声の設定を相互に接続できません。

### `dialogue_segments_json` Format

Dialogue TTS ノードは、次の形式のJSON文字列を受け取ります。

```json
{
  "schema": "kantan.dialogue.v1",
  "utterances": [
    {
      "index": 1,
      "speaker": "A",
      "text": "こんにちは。"
    },
    {
      "index": 2,
      "speaker": "B",
      "text": "こんにちは、調子はどう？"
    }
  ]
}
```

必須フィールド:

- `utterances`: 発話オブジェクトの配列
- `utterances[].speaker`: 話者キー
- `utterances[].text`: 読み上げるテキスト

任意フィールド:

- `schema`
- `source`
- `utterances[].index`
- `utterances[].timestamp`
- `utterances[].style`: その発話の話し方（v5 のみ）。Voice ノードの `style_caption` より優先されます。

`speaker_a_key` / `speaker_b_key` と一致した発話に、それぞれ
`voice_a` / `voice_b`（v2 では `ref_audio_config_a` / `ref_audio_config_b`）が使われます。

### Preparing Dialogue JSON With ScriptFlow

`ComfyUI-ScriptFlow` の `MultiOutputScript` を使うと、
`LLM Dialogue Cycle` の `transcript_text` から `dialogue_segments_json` を作れます。

たとえば、LLMの出力が次のように地の文を含む場合:

```text
[2026-05-16T12:00:01] A: 彼女は少し考えた。「こんにちは。」
[2026-05-16T12:00:02] B: 彼は笑った。「やあ。」「調子はどう？」
```

`「...」` の中だけを抽出すれば、TTSには次の内容だけが渡ります。

```json
{
  "utterances": [
    {
      "speaker": "A",
      "text": "こんにちは。"
    },
    {
      "speaker": "B",
      "text": "やあ。\n調子はどう？"
    }
  ]
}
```

この整形コードは `ComfyUI-ScriptFlow` 側のREADMEにサンプルとして記載しています。

### Input

v2 と v5 に共通の入力:

- `dialogue_segments_json`: 会話台本JSON
- `speaker_a_key`: default `A`
- `speaker_b_key`: default `B`
- `seed`
- `seed_mode`: `increment_per_utterance` / `fixed` / `randomize`
- `num_steps`
- `cfg_guidance_mode`
- `cfg_scale_text`: テキストの効きの強さ
- `cfg_scale_speaker`: 参照音声の効きの強さ
- `silence_ms`
- `fade_ms`
- `max_utterances`
- `skip_empty_text`
- `unknown_speaker_policy`: `error` / `skip` / `use_a` / `use_b`

モデルごとの入力は [Irodori-TTS v5](#irodori-tts-v5) と [Irodori-TTS v2](#irodori-tts-v2) にあります。

### Output

- `combined_audio`: 結合済み会話音声
- `dialogue_timing_json`: 各発話の開始/終了秒数
- `log_text`: 処理ログ

`dialogue_timing_json` の例:

```json
{
  "schema": "kantan.dialogue_timing.v1",
  "sample_rate": 24000,
  "silence_ms": 300,
  "fade_ms": 10,
  "utterances": [
    {
      "index": 1,
      "speaker": "A",
      "start_sec": 0.0,
      "end_sec": 2.14,
      "text": "こんにちは。"
    }
  ]
}
```

### Seed Behavior

`control before generate` は ComfyUI が `seed` ウィジェットに表示する標準UIです。
これは「実行ごとの元seed」を制御します。

`seed_mode` は、その元seedを会話内の各発話にどう配るかを制御します。

おすすめ:

```text
control before generate: fixed
seed_mode: increment_per_utterance
```

この場合:

```text
seed = 100
utterance 1 -> 100
utterance 2 -> 101
utterance 3 -> 102
```

毎回違う音声にしたい場合は、ComfyUI側の `control before generate` を randomize 系にして、
`seed_mode = increment_per_utterance` にすると、会話全体の再生成単位で自然にseedが変わります。

### Silence And Fade

`silence_ms` は発話間に挿入する無音の長さです。

`fade_ms` は各発話の先頭と末尾に入れる短いフェードです。
発話結合時のクリックノイズが気になる場合に有効です。

おすすめ:

```text
silence_ms: 300
fade_ms: 10
```

まだプツプツ音が気になる場合は、`fade_ms` を `15` から `20` 程度に上げてください。
語頭が丸く感じる場合は、`5` 程度に下げると自然になることがあります。

### Progress Log

発話ごとの生成進捗はコンソールに表示されます。

```text
[IrodoriTTS-v2 Dialogue TTS] processing utterance 1/6 index=1 speaker=A seed=100
[runtime] ...
[IrodoriTTS-v2 Dialogue TTS] completed utterance 1/6 index=1 speaker=A seed=100 samples=123456
```

## Irodori-TTS v5

[Irodori-TTS-v5-Small](https://huggingface.co/Aratako/Irodori-TTS-v5-Small) 用のノードです。
ComfyUI上では `DialogueTTS/IrodoriTTS-v5` カテゴリに表示されます。

<details>
<summary>v5 のノード、声の指定、タグ、設定</summary>

### v5 Nodes

- `IrodoriTTS-v5 Model Loader`: モデルと codec を読み込みます。
- `IrodoriTTS-v5 Voice`: 声と話し方を設定します。
- `IrodoriTTS-v5 Sampler`: 1つのテキストを音声化します。
- `IrodoriTTS-v5 Dialogue TTS`: 会話台本を1本の音声にします。`voice_a` / `voice_b` に Voice ノードをつなぎます。

### v5 Voice

- `ref_audio`: 声をクローンする参照音声。合計30秒程度以上のきれいな音声が推奨されています。使わない場合は `none` にします。
- `voice_caption`: 参照音声の代わりに、声を文章で指定します（例: `落ち着いた低い声の大人の男性`）。
- `style_caption`: 発話全体の話し方を文章で指定します（例: `明るく元気な話し方`）。参照音声とも併用できます。
  「録音」のように収録環境を連想させる言葉を入れると、音がこもることがあります。

`ref_audio` と `voice_caption` は同時に使えません。

`voice_caption` だけの場合、同じ文章でも seed が変わると別の声になります。
そのため Dialogue TTS では、参照音声のない話者は最初の発話の声を以降の発話にも使います。
別の実行でも同じ声を使いたい場合は、Sampler で気に入った音声を作り、それを `ref_audio` に指定してください。

### v5 Tags

v5 では絵文字による制御が廃止され、テキスト内のタグで話し方を指定します。
タグがないと平坦な読み方になりやすいため、先頭に1つ入れることをおすすめします。

```text
[cheerful]おはよう！[soft breathy giggle]よく眠れた？
<whisper>ここだけの話だよ。</whisper>
```

- `[...]`: 話し方や息づかい、笑い、間など。短い英語で書きます。
- `<whisper>`, `<soft>`, `<slow>`, `<fast>`, `<emphasis>`, `<stress>`, `<forceful>`: 囲んだ部分だけに効きます。閉じタグが必要です。

`「...」` の中だけを読み上げる台本化コードを使う場合は、LLMにタグを `「」` の内側へ書かせてください。
タグの例は[公式ガイド](https://github.com/Aratako/Irodori-TTS/blob/main/docs/inference.md)にあります。

### v5 Settings

- `cfg_scale_voice` / `cfg_scale_style` / `cfg_scale_tag`: `voice_caption`、`style_caption`、タグの効きの強さ
- `duration_scale`: 自動で予測した長さに掛ける倍率。大きいほどゆっくりになります。
- `seconds`（Sampler のみ）: 長さの直接指定。`0` で自動予測します。
- `enable_watermark`（Model Loader）: 電子透かしを入れます。別途 [`silentcipher`](https://github.com/SesameAILabs/silentcipher) のインストールが必要です。

### v5 Current Limits

- 続きの生成、LoRA、量子化版モデルには対応していません。
- NVIDIA GPU 向けの専用高速化カーネルは含めていません。

</details>

## Irodori-TTS v2

[Irodori-TTS-500M-v2](https://huggingface.co/Aratako/Irodori-TTS-500M-v2) 用のノードです。
ComfyUI上では `DialogueTTS/IrodoriTTS-v2` カテゴリに表示されます。

<details>
<summary>v2 のノードと設定</summary>

### v2 Nodes

- `IrodoriTTS-v2 Model Loader`: モデルと codec を読み込み、`irodori_model` を出力します。
- `IrodoriTTS-v2 Reference Audio`: 参照音声を選択し、`ref_audio_config` を出力します。
- `IrodoriTTS-v2 Sampler`: 1つのテキストを音声化し、`AUDIO` を出力します。Dialogue TTS では使用しません。
- `IrodoriTTS-v2 Dialogue TTS`: 会話台本を1本の音声にします。`ref_audio_config_a` / `ref_audio_config_b` に Reference Audio ノードをつなぎます。
- `IrodoriTTS-v2 Advanced CFG`: CFG関連の追加設定 `cfg_config` を出力します。
- `IrodoriTTS-v2 Rescale Config`: rescale / speaker K/V scale 関連の追加設定 `rescale_config` を出力します。
- `IrodoriTTS-v2 Emoji Selector`: 使用できる絵文字の一覧を表示します。ボタンをクリックすると、絵文字をクリップボードにコピーします。

### v2 Settings

Dialogue TTS の v2 だけの入力:

- `context_kv_cache`
- `cfg_config`: Advanced CFG の出力（任意）
- `rescale_config`: Rescale Config の出力（任意）

</details>

## Installation

1. `ComfyUI/custom_nodes/` にこのリポジトリを配置します。

   ```bash
   cd ComfyUI/custom_nodes
   git clone https://github.com/kantan-kanto/ComfyUI-DialogueTTS
   ```

   リポジトリ名の移行中は、旧URL `ComfyUI_IrodoriTTS-v2_Wrapper` を使用している場合があります。
   その場合は、以降のパス名を実際のフォルダ名に読み替えてください。

2. ComfyUI の仮想環境を有効化した上で依存関係をインストールします。

   ```bash
   pip install -r ComfyUI-DialogueTTS/requirements.txt
   ```

3. 使うモデルを checkpoints フォルダに手動で配置します。

   **v5**: [Irodori-TTS-v5-Small](https://huggingface.co/Aratako/Irodori-TTS-v5-Small) の
   `model.safetensors` と `tokenizer` フォルダを同じ場所に置きます。`tokenizer` フォルダがないと読み込めません。

   ```text
   ComfyUI/models/checkpoints/Irodori-TTS-v5-Small/
     model.safetensors
     tokenizer/
       tokenizer.json
       tokenizer_config.json
   ```

   **v2**: [IrodoriTTS-v2モデル](https://huggingface.co/Aratako/Irodori-TTS-500M-v2/blob/main/model.safetensors)
   を置きます。

   ```text
   ComfyUI/models/checkpoints/Irodori-TTS-500M-v2.safetensors
   ```

4. ComfyUI を再起動します。

### codec / tokenizer

codec weights（v2、v5 共通）と v2 の tokenizer は初回ロード時に自動取得されます。

- codec: [`Aratako/Semantic-DACVAE-Japanese-32dim`](https://huggingface.co/Aratako/Semantic-DACVAE-Japanese-32dim) の `weights.pth`、約410MB
- tokenizer: [`llm-jp/llm-jp-3-150m`](https://huggingface.co/llm-jp/llm-jp-3-150m)、約6MB

codec を手動配置したい場合は、次のいずれかに置くと自動取得を避けられます。

```text
ComfyUI/models/checkpoints/Semantic-DACVAE-Japanese-32dim-weights.pth
ComfyUI/models/vae/Semantic-DACVAE-Japanese-32dim-weights.pth
```

## Notes

- Dialogue TTS ノードは、v2、v5 とも2話者固定の会話TTSノードです。
- 3人以上の話者には現在対応していません。
- `dialogue_segments_json` の解析はこのノード内で行いますが、LLMの生ログ解析は行いません。
- LLM出力の整形や台本化は `ComfyUI-ScriptFlow` などのテキスト処理ノードで行うことを推奨します。
- モデル本体の自動ダウンロードは行いません。

## License And Acknowledgements

This repository is based on ComfyUI_IrodoriTTS_Wrapper by jupo-ai.
The original copyright notice and MIT License are preserved in `LICENSE`.

Original project:

- Original author: [jupo-ai](https://github.com/jupo-ai)
- The original repository is no longer available. Its commit history is preserved in this repository and in
  [gazai-io/ComfyUI_IrodoriTTS_Wrapper](https://github.com/gazai-io/ComfyUI_IrodoriTTS_Wrapper/tree/27f1cb2),
  which is developed separately.
- Copyright (c) 2026 jupo-ai
- License: MIT License

Irodori-TTS:

- Repository: https://github.com/Aratako/Irodori-TTS
- Copyright (c) 2026 Aratako
- License: MIT License
- The v5 inference code is included in `irodori_tts_v5/` with small changes, listed in
  [irodori_tts_v5/VENDORED.md](irodori_tts_v5/VENDORED.md)

This repository:

- Repository: https://github.com/kantan-kanto/ComfyUI-DialogueTTS
- Modifications Copyright (c) 2026 kantan-kanto
- License: MIT License

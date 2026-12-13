class CustomerPcm16Processor extends AudioWorkletProcessor {
  constructor() {
    super()
    this.targetSampleRate = 16000
    this.inputPosition = 0
    this.previousInput = new Float32Array(0)
    this.outputChunk = new Int16Array(320)
    this.outputOffset = 0
  }

  process(inputs, outputs) {
    const inputChannels = inputs[0]
    const outputChannels = outputs[0]

    if (outputChannels) {
      for (const channel of outputChannels) channel.fill(0)
    }

    if (!inputChannels || inputChannels.length === 0) return true

    const frameCount = inputChannels[0].length 
    if (frameCount === 0) return true

    const mono = new Float32Array(frameCount)

    for (let channel = 0; channel < inputChannels.length; channel += 1) {
      const samples = inputChannels[channel]

      for (let i = 0; i < frameCount; i += 1) {
        mono[i] += samples[i] / inputChannels.length
      }
    }

    const combined = new Float32Array(
      this.previousInput.length + mono.length
    )

    combined.set(this.previousInput)
    combined.set(mono, this.previousInput.length)

    const sourceStep = sampleRate / this.targetSampleRate

    while (this.inputPosition + 1 < combined.length) {
      const leftIndex = Math.floor(this.inputPosition)
      const fraction = this.inputPosition - leftIndex

      const left = combined[leftIndex]
      const right = combined[leftIndex + 1]
      const sample = left + (right - left) * fraction

      const pcmSample = Math.max(-1, Math.min(1, sample))

      this.outputChunk[this.outputOffset] =
        pcmSample < 0 ? pcmSample * 0x8000 : pcmSample * 0x7fff

      this.outputOffset += 1

      if (this.outputOffset === this.outputChunk.length) {
        const transferableChunk = this.outputChunk.buffer

        this.port.postMessage(
          { type: 'audio', buffer: transferableChunk },
          [transferableChunk]
        )

        this.outputChunk = new Int16Array(320)
        this.outputOffset = 0
      }

      this.inputPosition += sourceStep
    }

    const consumedSamples = Math.floor(this.inputPosition)

    this.previousInput = combined.slice(consumedSamples)
    this.inputPosition -= consumedSamples

    return true
  }
}

registerProcessor('customer-pcm16-processor', CustomerPcm16Processor)

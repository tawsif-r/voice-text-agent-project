import { useEffect, useState } from 'react'
// @ts-expect-error CSS is loaded by the application bundler.
import './App.css'
import VoiceWorkspace from './components/VoiceWorkspace'

type Theme = 'dark' | 'light'
type Page = 'home' | 'recording'

function App() {
  const [theme, setTheme] = useState<Theme>(() => {
    const savedTheme = localStorage.getItem('voicenest-theme')
    return savedTheme === 'light' ? 'light' : 'dark'
  })

  const [currentPage, setCurrentPage] = useState<Page>('home')
  const [settingsOpen, setSettingsOpen] = useState(false)

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('voicenest-theme', theme)
  }, [theme])

  const toggleTheme = () => {
    setTheme((current) =>
      current === 'dark' ? 'light' : 'dark'
    )
  }

  const openRecordingPage = () => {
    setSettingsOpen(false)
    setCurrentPage('recording')
  }

  const goHome = () => {
    setCurrentPage('home')
  }

  return (
    <div className="app-shell">

      {currentPage === 'home' ? (
        <main className="home-screen">

          <header className="app-header">

            <a href="#home" className="brand">
              <span className="brand-mark">V</span>

              <span className="brand-name">
                Voice<span>Nest</span>
              </span>
            </a>

            <div className="header-actions">

              <button
                type="button"
                className="icon-button"
                onClick={toggleTheme}
                aria-label="Change theme"
                title="Change theme"
              >
                {theme === 'dark' ? '☀' : '☾'}
              </button>

              <div className="settings-wrapper">

                <button
                  type="button"
                  className={`icon-button ${settingsOpen ? 'selected' : ''}`}
                  onClick={() => setSettingsOpen((open) => !open)}
                  aria-label="Settings"
                  aria-expanded={settingsOpen}
                  title="Settings"
                >
                  ⚙
                </button>

                {settingsOpen && (
                  <div className="settings-panel">

                    <span className="settings-title">
                      SETTINGS
                    </span>

                    <div className="setting-row">

                      <span>Appearance</span>

                      <button
                        type="button"
                        className="setting-theme-button"
                        onClick={toggleTheme}
                      >
                        {theme === 'dark' ? 'Dark' : 'Light'}
                        <span>
                          {theme === 'dark' ? '☾' : '☀'}
                        </span>
                      </button>

                    </div>

                  </div>
                )}

              </div>

            </div>

          </header>

          <section className="home-content" id="home">

            <div className="home-intro">

              <span className="home-eyebrow">
                YOUR VOICE. YOUR SPACE.
              </span>

              <h1>
                Let your thoughts
                <br />
                <span>flow naturally.</span>
              </h1>

              <p>
                A quieter space for your voice.
                Start whenever you're ready.
              </p>

            </div>

            <button
              type="button"
              className="start-recording-button"
              onClick={openRecordingPage}
            >
              <span className="start-button-icon">
                🎙
              </span>

              <span>START RECORDING</span>

              <span className="start-button-arrow">
                ↗
              </span>
            </button>

            <span className="home-footer-note">
              A MORE NATURAL WAY TO EXPRESS YOURSELF
            </span>

          </section>

        </main>
      ) : (
        <VoiceWorkspace onBack={goHome} />
      )}

    </div>
  )
}

export default App
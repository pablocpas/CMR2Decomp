#include <math.h>
#include "FloatToInt.h"
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include "Graphics.h"
#include "Sprite.h"
#include "Game.h"
#include "Sound.h"
#include "PcmWaveHeader.h"
#include "main.h"
#include "InstallInfo.h"
#include "GameInfo.h"
#include "FileBuffer.h"

SoundSlot *CSound::m_soundSlots[32];
BOOL CSound::m_soundSystemReady;
SoundSlot *CSound::m_soundSlotsEnd;

BOOL CSound::m_musicFileOpen;
BOOL CSound::m_musicBufferCreated;
BOOL CSound::m_musicStreamReady;
MMIOData *CSound::m_pMMIO;
IDirectSoundBuffer* CSound::m_pDirectSoundBuffer;
HACMSTREAM CSound::m_adpcmStream;
BOOL CSound::m_musicRestartPending;
BOOL CSound::m_musicPaused;
BOOL CSound::m_musicCloseCallbackRegistered = FALSE;
char CSound::m_musicPath[256];

// GLOBAL: CMR2 0x00520a3c
char g_strCouldNotCreateStreamingBuffer[36] = "Could not create streaming buffer";
// GLOBAL: CMR2 0x00520a60
char g_strCouldNotOpenAdpcm[44] = "Could not open Microsoft ADPCM Audio CODEC";
// GLOBAL: CMR2 0x00520a8c
char g_strCouldNotOpenMusicFile[28] = "Could not open music file";

BOOL Sound_CreateMusicStreamingBuffer(void);
BOOL Sound_OpenADPCMDecoder(void);
void Sound_NoOpMusicCallback(INT_PTR unused);
HRESULT Sound_StartLoopingMusicStream(int unused);

// Opens a music file (.wav with Microsoft ADPCM data) and prepares it for
// streaming: creates the streaming buffer and the ACM decoder; on failure the
// music is stopped again. The name is remembered in m_musicPath.
// match 74%: below the 90% bar; kept as FUNCTION on purpose so reccmp measures it (see CONVENCIONES)
// FUNCTION: CMR2 0x004a28d0
void CSound::OpenStreamingMusicFile(char *path) {
    if (m_soundSystemReady == 0)
        return;

    m_musicFileOpen = FALSE;
    m_musicBufferCreated = FALSE;
    m_musicStreamReady = FALSE;
    if (m_pMMIO != NULL) {
        CloseMMIO(m_pMMIO);
        if (m_pMMIO != NULL) {
            MMIOData *pMMIO = m_pMMIO;
            CloseAndCleanupMMIO(m_pMMIO);
            delete pMMIO;
            m_pMMIO = NULL;
        }
    }

    m_pMMIO = new MMIOData();
    if (m_pMMIO->Open(path) != 0) {
        Sound_NoOpMusicCallback((INT_PTR)g_strCouldNotOpenMusicFile);
    } else {
        m_musicFileOpen = TRUE;
        if (IsSoundCallSuccessful(Sound_CreateMusicStreamingBuffer()) != 0) {
            m_musicBufferCreated = TRUE;
            if (m_musicCloseCallbackRegistered == FALSE)
                CGame::RegisterCallback((void *)CloseMusicStreamResources, NULL);
            if (Sound_OpenADPCMDecoder() == 1) {
                m_musicStreamReady = TRUE;
                m_musicCloseCallbackRegistered = TRUE;
                strcpy(m_musicPath, path);
            } else {
                Sound_NoOpMusicCallback((INT_PTR)g_strCouldNotOpenAdpcm);
            }
        } else {
            Sound_NoOpMusicCallback((INT_PTR)g_strCouldNotCreateStreamingBuffer);
        }
    }
    if (m_musicStreamReady == FALSE)
        CloseMusicStreamAndClearPath(FALSE);
}
// FUNCTION: CMR2 0x004a2b50
void CSound::CloseMusicStreamAndClearPath(BOOL clearPath) {
    CloseMusicStreamResources();
    if (clearPath == 0) {
        m_musicCloseCallbackRegistered = FALSE;
        strcpy(m_musicPath, CMain::m_logFileBlankLine);
    }
}

// FUNCTION: CMR2 0x004a2ac0
BOOL __fastcall CSound::CloseMusicStreamResources(void) {
    MMIOData* pvVar1;

    if (m_musicFileOpen != 0) {
        if (m_musicStreamReady != 0) {
            CloseADPCMDecoder();
        }

        if (m_musicBufferCreated != 0) {
            StopDirectSoundBuffer();
            if (m_pDirectSoundBuffer != NULL) {
                m_pDirectSoundBuffer->Release();
            }

            m_pDirectSoundBuffer = NULL;
        }

        CloseMMIO(m_pMMIO);

        if (m_pMMIO != NULL) {
            pvVar1 = m_pMMIO;
            CloseAndCleanupMMIO(m_pMMIO);
            delete pvVar1;
        }

        m_pMMIO = NULL;
        m_musicFileOpen = FALSE;
        m_musicBufferCreated = FALSE;
        m_musicStreamReady = FALSE;
    }

    return TRUE;
}

// Converts one 16 KB block of the compressed music stream into pDst.
// FUNCTION: CMR2 0x004bd1b0
BOOL Sound_DecodeADPCMBlock(BYTE *pSrc, BYTE *pDst)
{
    ACMSTREAMHEADER header;

    memset(&header, 0, sizeof(header));
    header.pbSrc = pSrc;
    header.cbStruct = sizeof(header);
    header.cbSrcLength = 0x4000;
    header.pbDst = pDst;
    header.cbDstLength = 0xfe80;
    if (acmStreamPrepareHeader(CSound::m_adpcmStream, &header, 0) != 0)
        return FALSE;
    return acmStreamConvert(CSound::m_adpcmStream, &header, 0) == 0;
}

// FUNCTION: CMR2 0x004bd230
bool CSound::CloseADPCMDecoder(void) {
    return acmStreamClose(m_adpcmStream, 0) == 0;
}

// FUNCTION: CMR2 0x004a2f00
HRESULT CSound::StopDirectSoundBuffer(void) {
    DWORD status;

    if (m_musicStreamReady != 0) {
        if (m_pDirectSoundBuffer != NULL) {
            m_pDirectSoundBuffer->GetStatus(&status);
            if ((status & DSBSTATUS_PLAYING) != 0)
                IsSoundCallSuccessful(m_pDirectSoundBuffer->Stop());
        }

        m_musicRestartPending = FALSE;
    }

    return 0;
}


// FUNCTION: CMR2 0x004a3250
BOOL CSound::IsSoundCallSuccessful(HRESULT hr) {
    return hr >= 0;
}

// FUNCTION: CMR2 0x004bd960
MMRESULT __fastcall CSound::CloseMMIO(MMIOData* pMMIOData) {
    mmioClose(pMMIOData->hmmio, 0);
    return 0;
}

// FUNCTION: CMR2 0x004bd8c0
void __fastcall CSound::CloseAndCleanupMMIO(MMIOData* pMMIOData) {
    CloseMMIO(pMMIOData);
    
    if (pMMIOData->pBuffer != NULL) {
        delete pMMIOData->pBuffer;
        pMMIOData->pBuffer = NULL;
    }
}

// FUNCTION: CMR2 0x004a31f0
void CSound::SetMusicStreamVolume(int volume)
{
    LONG vol;

    if (m_musicStreamReady != 0) {
        if (volume == 0)
            vol = DSBVOLUME_MIN;
        else
            vol = (volume - 100) * 100 / 4;
        m_pDirectSoundBuffer->SetVolume(vol);
    }
}

// FUNCTION: CMR2 0x004bd250
BOOL CALLBACK AcmFormatEnumCallback(HACMDRIVERID hadid, LPACMFORMATDETAILS pafd, DWORD dwInstance, DWORD fdwSupport)
{
    AcmFindData *pFind = (AcmFindData *)dwInstance;

    if (pafd->dwFormatTag == pFind->wFormatTag &&
        pafd->pwfx->nSamplesPerSec == 44100 &&
        pafd->pwfx->nChannels == 2 &&
        (pafd->pwfx->wBitsPerSample == 16 || pFind->wFormatTag == WAVE_FORMAT_ADPCM))
    {
        pFind->hadid = hadid;
        return FALSE;
    }
    return TRUE;
}

// FUNCTION: CMR2 0x004bd2b0
BOOL CALLBACK AcmDriverEnumCallback(HACMDRIVERID hadid, DWORD dwInstance, DWORD fdwSupport)
{
    AcmFindData *pFind = (AcmFindData *)dwInstance;
    HACMDRIVER had;
    DWORD cbMaxFormat;
    WAVEFORMATEX *pwfx;
    ACMFORMATDETAILS afd;
    MMRESULT mmr;

    had = NULL;
    if (acmDriverOpen(&had, hadid, 0) == 0) {
        cbMaxFormat = 0;
        acmMetrics((HACMOBJ)had, ACM_METRIC_MAX_SIZE_FORMAT, &cbMaxFormat);
        if (cbMaxFormat < sizeof(WAVEFORMATEX))
            cbMaxFormat = sizeof(WAVEFORMATEX);

        pwfx = (WAVEFORMATEX *)malloc(cbMaxFormat);
        memset(pwfx, 0, cbMaxFormat);
        pwfx->cbSize = (WORD)(cbMaxFormat - sizeof(WAVEFORMATEX));
        pwfx->wFormatTag = pFind->wFormatTag;

        memset(&afd, 0, sizeof(afd));
        afd.cbStruct = sizeof(afd);
        afd.pwfx = pwfx;
        afd.cbwfx = cbMaxFormat;
        afd.dwFormatTag = pFind->wFormatTag;

        mmr = acmFormatEnum(had, &afd, AcmFormatEnumCallback, (DWORD)pFind, 0);
        free(pwfx);
        acmDriverClose(had, 0);

        if (pFind->hadid == NULL && mmr == 0)
            return TRUE;
    }
    return FALSE;
}

// FUNCTION: CMR2 0x004bd3c0
HACMDRIVERID AcmFindDriver(WORD wFormatTag)
{
    AcmFindData find;

    find.hadid = NULL;
    find.wFormatTag = wFormatTag;
    if (acmDriverEnum(AcmDriverEnumCallback, (DWORD)&find, 0) != 0)
        return NULL;
    return find.hadid;
}

// FUNCTION: CMR2 0x004bd400
WAVEFORMATEX *AcmGetDriverFormat(HACMDRIVERID hadid, WORD wFormatTag)
{
    HACMDRIVER had;
    DWORD cbMaxFormat;
    WAVEFORMATEX *pwfx;
    ACMFORMATDETAILS afd;
    AcmFindData find;
    MMRESULT mmr;

    had = NULL;
    if (acmDriverOpen(&had, hadid, 0) == 0) {
        cbMaxFormat = 0;
        acmMetrics((HACMOBJ)had, ACM_METRIC_MAX_SIZE_FORMAT, &cbMaxFormat);
        if (cbMaxFormat < sizeof(WAVEFORMATEX))
            cbMaxFormat = sizeof(WAVEFORMATEX);

        pwfx = (WAVEFORMATEX *)malloc(cbMaxFormat);
        memset(pwfx, 0, cbMaxFormat);
        pwfx->cbSize = (WORD)(cbMaxFormat - sizeof(WAVEFORMATEX));
        pwfx->wFormatTag = wFormatTag;

        memset(&afd, 0, sizeof(afd));
        afd.cbStruct = sizeof(afd);
        afd.pwfx = pwfx;
        afd.cbwfx = cbMaxFormat;
        afd.dwFormatTag = wFormatTag;

        find.wFormatTag = wFormatTag;
        find.hadid = NULL;
        mmr = acmFormatEnum(had, &afd, AcmFormatEnumCallback, (DWORD)&find, 0);
        acmDriverClose(had, 0);

        if (find.hadid != NULL && mmr == 0)
            return pwfx;
        free(pwfx);
    }
    return NULL;
}

// FUNCTION: CMR2 0x004bd520
HRESULT ReadMMIO(HMMIO hmmioIn, MMCKINFO *pckInRIFF, WAVEFORMATEX **ppwfxInfo)
{
    MMCKINFO ckIn;
    PCMWAVEFORMAT pcmWaveFormat;

    *ppwfxInfo = NULL;

    if (0 != mmioDescend(hmmioIn, pckInRIFF, NULL, 0))
        return E_FAIL;

    if (pckInRIFF->ckid != FOURCC_RIFF)
        return E_FAIL;
    if (pckInRIFF->fccType != mmioFOURCC('W', 'A', 'V', 'E'))
        return E_FAIL;

    ckIn.ckid = mmioFOURCC('f', 'm', 't', ' ');
    if (0 != mmioDescend(hmmioIn, &ckIn, pckInRIFF, MMIO_FINDCHUNK))
        return E_FAIL;

    if (ckIn.cksize < (LONG)sizeof(PCMWAVEFORMAT))
        return E_FAIL;

    if (mmioRead(hmmioIn, (HPSTR)&pcmWaveFormat, sizeof(pcmWaveFormat)) != sizeof(pcmWaveFormat))
        return E_FAIL;

    if (pcmWaveFormat.wf.wFormatTag == WAVE_FORMAT_PCM) {
        *ppwfxInfo = new WAVEFORMATEX;
        if (NULL == *ppwfxInfo)
            return E_FAIL;

        memcpy(*ppwfxInfo, &pcmWaveFormat, sizeof(pcmWaveFormat));
        (*ppwfxInfo)->cbSize = 0;
    } else {
        WORD cbExtraBytes = 0L;
        if (mmioRead(hmmioIn, (CHAR *)&cbExtraBytes, sizeof(WORD)) != sizeof(WORD))
            return E_FAIL;

        *ppwfxInfo = (WAVEFORMATEX *)new CHAR[sizeof(WAVEFORMATEX) + cbExtraBytes];
        if (NULL == *ppwfxInfo)
            return E_FAIL;

        memcpy(*ppwfxInfo, &pcmWaveFormat, sizeof(pcmWaveFormat));
        (*ppwfxInfo)->cbSize = cbExtraBytes;

        if (mmioRead(hmmioIn, (CHAR *)(((BYTE *)&((*ppwfxInfo)->cbSize)) + sizeof(WORD)), cbExtraBytes) != cbExtraBytes)
            goto fail;
    }

    if (0 != mmioAscend(hmmioIn, &ckIn, 0)) {
        delete *ppwfxInfo;
        *ppwfxInfo = NULL;
        return E_FAIL;
    }
    return S_OK;

fail:
    delete *ppwfxInfo;
    *ppwfxInfo = NULL;
    return E_FAIL;
}

// FUNCTION: CMR2 0x004bd6b0
HRESULT WaveOpenFile(LPSTR strFileName, HMMIO *phmmioIn, WAVEFORMATEX **ppwfxInfo, MMCKINFO *pckInRIFF)
{
    HRESULT hr;
    HMMIO hmmioIn;

    hmmioIn = mmioOpen(strFileName, NULL, MMIO_ALLOCBUF | MMIO_READ);
    while (hmmioIn == NULL) {
        if (!CInstallInfo::ShowNoCDErrorMessage())
            return E_FAIL;
        hmmioIn = mmioOpen(strFileName, NULL, MMIO_ALLOCBUF | MMIO_READ);
    }

    if (FAILED(hr = mmioSetBuffer(hmmioIn, NULL, 0x4000, 0)))
        return E_FAIL;

    if (FAILED(hr = ReadMMIO(hmmioIn, pckInRIFF, ppwfxInfo))) {
        mmioClose(hmmioIn, 0);
        return hr;
    }

    *phmmioIn = hmmioIn;
    return S_OK;
}

// FUNCTION: CMR2 0x004bd740
HRESULT WaveStartDataRead(HMMIO *phmmioIn, MMCKINFO *pckIn, MMCKINFO *pckInRIFF, DWORD *pdwSize)
{
    if (-1 == mmioSeek(*phmmioIn, pckInRIFF->dwDataOffset + sizeof(FOURCC), SEEK_SET))
        return E_FAIL;

    pckIn->ckid = mmioFOURCC('d', 'a', 't', 'a');
    if (0 != mmioDescend(*phmmioIn, pckIn, pckInRIFF, MMIO_FINDCHUNK))
        return E_FAIL;

    *pdwSize = pckIn->cksize;
    return S_OK;
}

// FUNCTION: CMR2 0x004bd7b0
HRESULT WaveReadFile(HMMIO hmmioIn, UINT cbRead, BYTE *pbDest, MMCKINFO *pckIn, UINT *cbActualRead)
{
    MMIOINFO mmioinfoIn;
    UINT cbDataIn;
    int cbCopySize;
    int cbLeft;

    *cbActualRead = 0;

    if (0 != mmioGetInfo(hmmioIn, &mmioinfoIn, 0))
        return E_FAIL;

    cbDataIn = cbRead;
    if (cbDataIn > pckIn->cksize)
        cbDataIn = pckIn->cksize;

    pckIn->cksize -= cbDataIn;

    cbLeft = cbDataIn;
    while (cbLeft > 0) {
        if (mmioinfoIn.pchNext == mmioinfoIn.pchEndRead) {
            if (0 != mmioAdvance(hmmioIn, &mmioinfoIn, MMIO_READ))
                return E_FAIL;

            if (mmioinfoIn.pchNext == mmioinfoIn.pchEndRead)
                return E_FAIL;
        }

        cbCopySize = mmioinfoIn.pchEndRead - mmioinfoIn.pchNext;
        if (cbLeft <= cbCopySize)
            cbCopySize = cbLeft;
        cbLeft -= cbCopySize;

        memcpy(pbDest, mmioinfoIn.pchNext, cbCopySize);
        pbDest += cbCopySize;
        mmioinfoIn.pchNext += cbCopySize;
    }

    if (0 != mmioSetInfo(hmmioIn, &mmioinfoIn, 0))
        return E_FAIL;

    *cbActualRead = cbDataIn;
    return S_OK;
}

// FUNCTION: CMR2 0x004bd8b0
MMIOData::MMIOData()
{
    pBuffer = NULL;
}

// FUNCTION: CMR2 0x004bd8e0
HRESULT MMIOData::Open(LPSTR strFileName)
{
    HRESULT hr;

    if (pBuffer != NULL) {
        delete pBuffer;
        pBuffer = NULL;
    }

    hr = WaveOpenFile(strFileName, &hmmio, &pBuffer, &ckRiff);
    if (SUCCEEDED(hr))
        hr = StartDataRead();
    return hr;
}

// FUNCTION: CMR2 0x004bd920
HRESULT MMIOData::StartDataRead(void)
{
    return WaveStartDataRead(&hmmio, &ck, &ckRiff, &dwSize);
}

// FUNCTION: CMR2 0x004bd940
HRESULT MMIOData::Read(UINT cbRead, BYTE *pbDest, UINT *pcbRead)
{
    return WaveReadFile(hmmio, cbRead, pbDest, &ck, pcbRead);
}

// Releases the sound data held by one slot and clears the slot.
// FUNCTION: CMR2 0x004b7620
void CSound::ReleaseSoundSlotData(int index)
{
    CFileBuffer::FreeGenericFileBuffer(m_soundSlots[index]);
    m_soundSlots[index] = NULL;
}

// Polls the buffer status and (re)starts it with the given play flags.
// FUNCTION: CMR2 0x004a23f0
void CSound::EnsureBufferPlaying(IDirectSoundBuffer *pBuffer, int flags)
{
    DWORD status;

    status = 0;
    IsSoundCallSuccessful(pBuffer->GetStatus(&status));
    IsSoundCallSuccessful(pBuffer->Play(0, 0, flags));
}

// Drops a finished sound slot: restarts looping sounds, otherwise releases the
// buffer once the slot stops asking for it.
// FUNCTION: CMR2 0x004a27c0
void CSound::UpdateFinishedSoundSlot(SoundSlot *pSlot)
{
    DWORD status;
    IDirectSoundBuffer *pBuffer;

    status = 0;
    pBuffer = pSlot->pBuffer;
    if (pBuffer != NULL) {
        IsSoundCallSuccessful(pBuffer->GetStatus(&status));
        if (status & 1)
            return;
        if (pSlot->looping != 0) {
            EnsureBufferPlaying(pSlot->pLoopBuffer, 1);
            return;
        }
        if (pSlot->ownsBuffer != 0) {
            pBuffer = pSlot->pBuffer;
            if (pBuffer != NULL && pBuffer->Release() == 0)
                pSlot->pBuffer = NULL;
        }
        ReleaseSoundSlotData(pSlot->id);
    }
}

// FUNCTION: CMR2 0x004a28c0
void CSound::NoOpSoundDeviceCallback(void)
{
}

// FUNCTION: CMR2 0x004b7b10
void CSound::RunSoundDeviceCallback(void)
{
    NoOpSoundDeviceCallback();
}

// Stops the shared DirectSound buffer when it is still playing.
// FUNCTION: CMR2 0x004a31a0
void CSound::StopSharedMusicBuffer(void)
{
    DWORD status;

    if (m_musicFileOpen != 0 && m_pDirectSoundBuffer != NULL) {
        m_pDirectSoundBuffer->GetStatus(&status);
        if (status & 1) {
            IsSoundCallSuccessful(m_pDirectSoundBuffer->Stop());
            m_musicRestartPending = 1;
        }
    }
}

// ACM driver id of the Microsoft ADPCM codec, found by Sound_FindADPCMDriver
// (format tag 2) and opened by Sound_OpenADPCMDecoder.
// GLOBAL: CMR2 0x00816978
HACMDRIVERID g_adpcmDriverId;

// FUNCTION: CMR2 0x004bd100
BOOL Sound_FindADPCMDriver(void)
{
    HACMDRIVERID id;

    id = AcmFindDriver(2);
    g_adpcmDriverId = id;
    return id != NULL;
}

WAVEFORMATEX *AcmGetDriverFormat(HACMDRIVERID hadid, WORD wFormatTag);

// Opens the ACM stream that decodes the ADPCM music into PCM.
// FUNCTION: CMR2 0x004bd120
BOOL Sound_OpenADPCMDecoder(void)
{
    WAVEFORMATEX *pSrc;
    WAVEFORMATEX *pDst;
    HACMDRIVER had;

    CSound::m_adpcmStream = 0;
    pSrc = AcmGetDriverFormat(g_adpcmDriverId, 2);
    if (pSrc == NULL)
        return FALSE;
    pDst = AcmGetDriverFormat(g_adpcmDriverId, 1);
    if (pDst == NULL)
        return FALSE;
    had = 0;
    if (acmDriverOpen(&had, g_adpcmDriverId, 0) != 0)
        return FALSE;
    return acmStreamOpen(&CSound::m_adpcmStream, had, pSrc, pDst, NULL, 0, 0, ACM_STREAMOPENF_NONREALTIME) == 0;
}

// FUNCTION: CMR2 0x004a3160
void CSound::PauseMusicStreaming(void)
{
    if (m_musicStreamReady != 0) {
        m_musicPaused = 1;
        StopSharedMusicBuffer();
    }
}

// Ring buffer of the music stream: 8 blocks of 0xfe80 PCM bytes each.
// Block the DirectSound play cursor is in (0..7), lo/0xfe80.
// GLOBAL: CMR2 0x005a2710
int g_musicPlaybackBlock;
// Block Sound_DecodeMusicBlocks writes next (0..7, wraps after 8); also the
// unit of the Lock offset in Sound_RefillMusicBufferRegions.
// GLOBAL: CMR2 0x005a2714
int g_musicDecodeBlock;
// Blocks between the decode and playback cursors, i.e. how many can be refilled.
// GLOBAL: CMR2 0x005a2718
int g_musicRefillBlockCount;

typedef HRESULT (__stdcall *DPSoundMethod2)(void *pThis, void *a1, void *a2);

// FUNCTION: CMR2 0x004a2d30
void Sound_UpdateMusicRingBufferCursor(void)
{
    int lo, hi;
    unsigned int v;

    CSound::IsSoundCallSuccessful(((DPSoundMethod2)(*(void ***)CSound::m_pDirectSoundBuffer)[0x10 / 4])(
        CSound::m_pDirectSoundBuffer, &lo, &hi));
    v = (unsigned int)lo / 0xfe80u;
    g_musicPlaybackBlock = (int)v;
    v -= g_musicDecodeBlock;
    if ((int)v > 0)
        g_musicRefillBlockCount = (int)v;
    else
        g_musicRefillBlockCount = (int)v + 8;
    g_musicRefillBlockCount--;
}

extern int g_musicStreamBufferBytes;

// Decodes `count` 16 KB blocks of the music file into pDst (0xfe80 bytes of
// PCM each). At the end of the file the block is padded to the ADPCM block size
// and the file is rewound, so the music loops.
// FUNCTION: CMR2 0x004a2d90
HRESULT Sound_DecodeMusicBlocks(BYTE *pDst, int count)
{
    BYTE buffer[0x4000];
    UINT read;
    BYTE *pOut;
    UINT pos;
    UINT pad;
    UINT blocks;
    HRESULT hr;
    int i;

    for (i = 0; i < count; i++) {
        pOut = pDst + i * 0xfe80;
        hr = CSound::m_pMMIO->Read(0x4000, buffer, &read);
        if (hr != 0)
            return hr;
        if (read < 0x4000) {
            pos = read;
            do {
                pad = 0x800 - (read & 0x7ff);
                memset(buffer + read, 0, pad);
                pos += pad;
                Sound_DecodeADPCMBlock(buffer, pOut);
                blocks = FTOI(UINT, X87S_MUL(X87S_LOAD(read), (1.0f / 2048.0f)));
                CSound::IsSoundCallSuccessful(CSound::m_pMMIO->StartDataRead());
                CSound::IsSoundCallSuccessful(CSound::m_pMMIO->Read(0x4000 - pos, buffer + pos, &read));
                Sound_DecodeADPCMBlock(buffer, pDst + (blocks + 0xfe80) * i);
                pos += read;
            } while (pos < 0x4000);
        } else {
            Sound_DecodeADPCMBlock(buffer, pOut);
        }
        g_musicDecodeBlock++;
        if (g_musicDecodeBlock == 8)
            g_musicDecodeBlock = 0;
    }
    return 0;
}

// Rewinds the music file and fills the whole streaming buffer from the start.
// FUNCTION: CMR2 0x004a2c70
HRESULT Sound_RewindAndFillMusicBuffer(int unused)
{
    void *pAudio1 = NULL;
    void *pAudio2 = NULL;
    DWORD bytes1;
    DWORD bytes2;

    if (CSound::m_pDirectSoundBuffer == NULL)
        return E_FAIL;
    CSound::m_pMMIO->StartDataRead();
    CSound::m_pDirectSoundBuffer->SetCurrentPosition(0);
    Sound_UpdateMusicRingBufferCursor();
    CSound::IsSoundCallSuccessful(CSound::m_pDirectSoundBuffer->Lock(0, g_musicStreamBufferBytes, &pAudio1, &bytes1, &pAudio2, &bytes2, 0));
    CSound::IsSoundCallSuccessful(Sound_DecodeMusicBlocks((BYTE *)pAudio1, 8));
    CSound::IsSoundCallSuccessful(CSound::m_pDirectSoundBuffer->Unlock(pAudio1, bytes1, pAudio2, bytes2));
    return 0;
}

// Restarts playing the currently opened music stream if one is open.
// FUNCTION: CMR2 0x004a2f50
int Sound_RestartOpenedMusicStream(void)
{
    if (CSound::m_musicStreamReady != 0) {
        CSound::StopDirectSoundBuffer();
        Sound_StartLoopingMusicStream(1);
    }
    return 0;
}

// Restores the streaming buffer if it was lost, then refills it.
// FUNCTION: CMR2 0x004a2f70
HRESULT Sound_RestoreLostMusicBuffer(int unused)
{
    DWORD status;
    HRESULT hr;

    if (CSound::m_pDirectSoundBuffer != NULL) {
        hr = CSound::m_pDirectSoundBuffer->GetStatus(&status);
        if (hr < 0)
            return hr;
        if (status & DSBSTATUS_BUFFERLOST) {
            do {
                if (CSound::m_pDirectSoundBuffer->Restore() == DSERR_BUFFERLOST)
                    Sleep(10);
            } while (CSound::m_pDirectSoundBuffer->Restore() != 0);
            hr = Sound_RewindAndFillMusicBuffer(unused);
            if (hr < 0)
                return hr;
        }
    }
    return 0;
}

// GLOBAL: CMR2 0x00520aa8
char g_strCouldNotPlayMusicFile[28] = "Could not play music file";
// GLOBAL: CMR2 0x00520ac4
char g_strCouldNotFillMusicBuffer[28] = "Could not fill music buffer";
// GLOBAL: CMR2 0x00520ae0
char g_strCouldNotRestoreMusicBuffer[32] = "Could not restore music buffer";

void Sound_NoOpMusicCallback(INT_PTR unused);

// Starts playing the opened music from the beginning, looping.
// FUNCTION: CMR2 0x004a2bd0
HRESULT Sound_StartLoopingMusicStream(int unused)
{
    if (CSound::m_musicStreamReady != 0) {
        g_musicPlaybackBlock = 0;
        g_musicDecodeBlock = 0;
        CSound::m_musicRestartPending = FALSE;
        CSound::m_musicPaused = FALSE;
        if (CSound::m_pDirectSoundBuffer == NULL)
            return E_FAIL;
        if (CSound::IsSoundCallSuccessful(Sound_RestoreLostMusicBuffer(unused)) == 0)
            Sound_NoOpMusicCallback((INT_PTR)g_strCouldNotRestoreMusicBuffer);
        if (CSound::IsSoundCallSuccessful(Sound_RewindAndFillMusicBuffer(unused)) == 0)
            Sound_NoOpMusicCallback((INT_PTR)g_strCouldNotFillMusicBuffer);
        if (CSound::IsSoundCallSuccessful(CSound::m_pDirectSoundBuffer->Play(0, 0, DSBPLAY_LOOPING)) == 0)
            Sound_NoOpMusicCallback((INT_PTR)g_strCouldNotPlayMusicFile);
    }
    return 0;
}

// One chunk (0xfe80 bytes) as a 16.16 fraction; the original's constant block.
// GLOBAL: CMR2 0x00511420
extern const float g_floatOneOver65152 = 1.0f / 0xfe80;

// Refills the part of the streaming buffer that has already been played.

// FUNCTION: CMR2 0x004a3050
HRESULT Sound_RefillMusicBufferRegions(int unused)
{
    void *pAudio1 = NULL;
    void *pAudio2 = NULL;
    DWORD bytes2;
    DWORD bytes1;

    Sound_UpdateMusicRingBufferCursor();
    if (g_musicRefillBlockCount > 0) {
        if (CSound::m_pDirectSoundBuffer->Lock(g_musicDecodeBlock * 0xfe80, g_musicRefillBlockCount * 0xfe80,
                                               &pAudio1, &bytes1, &pAudio2, &bytes2, 0) == 0) {
            if (pAudio1 != NULL) {
                UINT n1 = FTOI(UINT, X87S_MUL(X87S_LOAD(bytes1), g_floatOneOver65152));
                CSound::IsSoundCallSuccessful(Sound_DecodeMusicBlocks((BYTE *)pAudio1, n1));
            }
            if (pAudio2 != NULL) {
                UINT n2 = FTOI(UINT, X87S_MUL(X87S_LOAD(bytes2), g_floatOneOver65152));
                CSound::IsSoundCallSuccessful(Sound_DecodeMusicBlocks((BYTE *)pAudio2, n2));
            }
            CSound::IsSoundCallSuccessful(CSound::m_pDirectSoundBuffer->Unlock(pAudio1, bytes1, pAudio2, bytes2));
        }
    }
    return 0;
}

// Per-frame music update: keeps the streaming buffer filled while it plays,
// or restarts it after a pause.
// FUNCTION: CMR2 0x004a2fe0
void Sound_UpdateMusicStreaming(void)
{
    DWORD status;

    if (CSound::m_musicPaused == 0 && CSound::m_musicStreamReady != 0) {
        if (CSound::m_musicRestartPending == 0) {
            CSound::m_pDirectSoundBuffer->GetStatus(&status);
            if (status & DSBSTATUS_PLAYING) {
                Sound_RefillMusicBufferRegions(1);
                CSound::m_musicRestartPending = FALSE;
                return;
            }
        } else {
            CSound::IsSoundCallSuccessful(CSound::m_pDirectSoundBuffer->Play(0, 0, DSBPLAY_LOOPING));
        }
        CSound::m_musicRestartPending = FALSE;
    }
}

// FUNCTION: CMR2 0x004a2430
int Sound_IsSlotPlayingOrPending(SoundSlot *pSlot)
{
    DWORD status1 = 0;
    DWORD status2 = 0;
    int result;

    CSound::IsSoundCallSuccessful(pSlot->pBuffer->GetStatus(&status1));
    if (pSlot->pLoopBuffer != NULL)
        CSound::IsSoundCallSuccessful(pSlot->pLoopBuffer->GetStatus(&status2));
    result = 1;
    if ((status1 & 1) == 0) {
        if (pSlot->looping == 0)
            result = 0;
    }
    return result;
}

// Per-sample 3D interfaces and buffers loaded by the sound bank.
// GLOBAL: CMR2 0x005a1fc8
IDirectSound3DBuffer *g_sound3DBuffers[200];
// GLOBAL: CMR2 0x005a23ec
IDirectSoundBuffer *g_soundBuffers[200];
// Non-zero selects DSBCAPS_LOCHARDWARE for the primary buffer and
// DSBCAPS_LOCDEFER for 3D sample buffers (Sound_InitDevice).
// GLOBAL: CMR2 0x005a283c
BOOL g_soundUseHardwareBuffers;

extern IDirectSound *g_pDirectSound;
void Sound_ApplySlotFrequency(SoundSlot *pSlot);
BOOL Sound_IsModernWindowsVersion(void);
int Sound_GetMasterVolume(void);
SoundSlot *Sound_GetSlot(int index);

// The original imported DirectSoundCreate from DSOUND.dll (the SilentPatch exe
// routes it through SPCMR2.dll ordinal 1).
#pragma comment(lib, "third_party/dx7sdk-7001/lib/dsound.lib")

// 3D sound enabled (primary buffer with CTRL3D and a listener)
// GLOBAL: CMR2 0x005a2838
BOOL g_sound3DEnabled;
// Speaker configuration read from DirectSound (DSSPEAKER_*)
// GLOBAL: CMR2 0x00520890
DWORD g_soundSpeakerConfig = DSSPEAKER_STEREO;

extern IDirectSoundBuffer *g_pPrimary3DListener;
extern int g_sound3DListenerReady;
BOOL Sound_FindADPCMDriver(void);

// Creates the DirectSound device and sets the format of the primary buffer
// (16-bit PCM at sampleRate; mono when the speakers are mono). bits and
// unused are ignored: the original always uses 16 bits.
// FUNCTION: CMR2 0x004a1d60
BOOL Sound_InitDevice(int sampleRate, int channels, int bits, int unused)
{
    IDirectSoundBuffer *pPrimary;
    WAVEFORMATEX format;
    DSBUFFERDESC desc;

    if (!CSound::IsSoundCallSuccessful(DirectSoundCreate(NULL, &g_pDirectSound, NULL)))
        return FALSE;
    if (!CSound::IsSoundCallSuccessful(g_pDirectSound->SetCooperativeLevel(CMain::m_hWndList[CMain::m_hWndIx], DSSCL_PRIORITY)))
        return FALSE;

    if (Sound_IsModernWindowsVersion() && (g_pDirectSound->GetSpeakerConfig(&g_soundSpeakerConfig), (BYTE)g_soundSpeakerConfig == DSSPEAKER_MONO))
        channels = 1;
    if (channels == 1)
        g_sound3DEnabled = FALSE;

    memset(&desc, 0, sizeof(desc));
    desc.dwSize = sizeof(desc);
    desc.dwFlags = g_soundUseHardwareBuffers ? DSBCAPS_PRIMARYBUFFER | DSBCAPS_LOCHARDWARE : DSBCAPS_PRIMARYBUFFER | DSBCAPS_LOCSOFTWARE;
    if (g_sound3DEnabled)
        desc.dwFlags |= DSBCAPS_CTRL3D;
    desc.dwBufferBytes = 0;
    desc.lpwfxFormat = NULL;

    memset(&format, 0, sizeof(format));
    format.wFormatTag = WAVE_FORMAT_PCM;
    format.nChannels = (WORD)channels;
    format.nSamplesPerSec = sampleRate;
    format.wBitsPerSample = 16;
    format.nBlockAlign = (WORD)(channels * 2);
    format.nAvgBytesPerSec = format.nBlockAlign * sampleRate;

    if (!CSound::IsSoundCallSuccessful(g_pDirectSound->CreateSoundBuffer(&desc, &pPrimary, NULL)))
        return FALSE;
    if (!CSound::IsSoundCallSuccessful(pPrimary->SetFormat(&format)))
        return FALSE;
    if (g_sound3DEnabled) {
        if (!CSound::IsSoundCallSuccessful(pPrimary->QueryInterface(IID_IDirectSound3DListener, (LPVOID *)&g_pPrimary3DListener)))
            return FALSE;
        g_sound3DListenerReady = 1;
    }

    Sound_FindADPCMDriver();
    CSound::m_musicCloseCallbackRegistered = FALSE;
    strcpy(CSound::m_musicPath, CMain::m_logFileBlankLine);
    CSound::m_pMMIO = NULL;
    if (pPrimary != NULL)
        pPrimary->Release();
    return TRUE;
}

// GLOBAL: CMR2 0x00520a34
char g_strWave[8] = "WAVE";

int Sound_GetLoadedSampleCount(void);
BOOL Sound_CreatePcmSampleBuffer(IDirectSound *pDS, IDirectSoundBuffer **ppBuffer, DWORD rate, int bits, int channels, int is3D,
                  DWORD size);
BOOL Sound_CopyBufferData(IDirectSoundBuffer *pBuffer, DWORD offset, void *pData, DWORD size);

// Loads a .wav from pFile into the next free sample slot: creates its buffer
// (a 3D one when flags & 1 and 3D sound is on) and copies the PCM data.
// The file buffer is freed unless it lives inside the archive.
// FUNCTION: CMR2 0x004a1f50
BOOL Sound_LoadWave(char *name, BYTE flags, GenericFile *pFile)
{
    PcmWaveHeader *pWave;
    BYTE inArchive;
    int channels, bits;
    DWORD rate;
    BYTE *pData;
    int slot;

    pWave = (PcmWaveHeader *)CGenericFileLoader::FindFile(pFile, name, &inArchive, NULL, 0);
    if (pWave == NULL)
        return FALSE;

    if (strncmp(pWave->waveId, g_strWave, 4) == 0) {
        channels = pWave->channels;
        rate = pWave->sampleRate;
        bits = pWave->bitsPerSample;
        pData = (BYTE *)(pWave + 1);
        if ((flags & 1) == 0 || !g_sound3DEnabled) {
            if (!Sound_CreatePcmSampleBuffer(g_pDirectSound, &g_soundBuffers[Sound_GetLoadedSampleCount()], rate, bits, channels, 0,
                              pWave->dataSize))
                return FALSE;
            Sound_CopyBufferData(g_soundBuffers[Sound_GetLoadedSampleCount()], 0, pData, pWave->dataSize);
        } else {
            if (!Sound_CreatePcmSampleBuffer(g_pDirectSound, &g_soundBuffers[Sound_GetLoadedSampleCount()], rate, bits, channels, 1,
                              pWave->dataSize))
                return FALSE;
            if (CSound::IsSoundCallSuccessful(g_soundBuffers[Sound_GetLoadedSampleCount()]->QueryInterface(IID_IDirectSound3DBuffer,
                                                                            (LPVOID *)&g_sound3DBuffers[Sound_GetLoadedSampleCount()]))) {
                if (!Sound_CopyBufferData(g_soundBuffers[Sound_GetLoadedSampleCount()], 0, pData, pWave->dataSize))
                    return FALSE;
                CSound::IsSoundCallSuccessful(g_sound3DBuffers[Sound_GetLoadedSampleCount()]->SetMode(DS3DMODE_NORMAL, DS3D_DEFERRED));
            }
        }
    }
    if (inArchive == 0)
        CFileBuffer::FreeGenericFileBuffer(pWave);
    return TRUE;
}

// Creates a PCM buffer of the given format (3D buffers use the HRTF light
// algorithm on Windows 98 and later).
// match 84%: below the 90% bar; kept as FUNCTION on purpose so reccmp measures it (see CONVENCIONES)
// The 3D algorithm and null GUIDs come from the SDK; the original keeps them at
// these addresses (same values).
// GLOBAL: CMR2 0x00511ca8
// DS3DALG_HRTF_LIGHT
// GLOBAL: CMR2 0x00513ea8
// GUID_NULL

// FUNCTION: CMR2 0x004a20c0
BOOL Sound_CreatePcmSampleBuffer(IDirectSound *pDS, IDirectSoundBuffer **ppBuffer, DWORD rate, int bits, int channels, int is3D,
                  DWORD size)
{
    PCMWAVEFORMAT format;
    DSBUFFERDESC desc;

    memset(&format, 0, sizeof(format));
    format.wf.nSamplesPerSec = rate;
    format.wf.nBlockAlign = (WORD)channels * bits / 8;
    format.wf.wFormatTag = WAVE_FORMAT_PCM;
    format.wf.nChannels = channels;
    format.wf.nAvgBytesPerSec = format.wf.nBlockAlign * rate;
    memset(&desc, 0, sizeof(desc));
    format.wBitsPerSample = bits;
    desc.dwSize = sizeof(desc);
    if (g_soundUseHardwareBuffers && is3D)
        desc.dwFlags = DSBCAPS_LOCDEFER | DSBCAPS_CTRLVOLUME | DSBCAPS_CTRLFREQUENCY;
    else
        desc.dwFlags = DSBCAPS_CTRLVOLUME | DSBCAPS_CTRLFREQUENCY | DSBCAPS_LOCSOFTWARE;
    if (channels == 2)
        desc.dwFlags |= DSBCAPS_CTRLPAN;
    if (is3D) {
        desc.dwFlags |= DSBCAPS_CTRL3D | DSBCAPS_MUTE3DATMAXDISTANCE;
        if (Sound_IsModernWindowsVersion())
            desc.guid3DAlgorithm = DS3DALG_HRTF_LIGHT;
        else
            desc.guid3DAlgorithm = GUID_NULL;
    }
    desc.dwBufferBytes = size;
    desc.lpwfxFormat = (LPWAVEFORMATEX)&format;
    return CSound::IsSoundCallSuccessful(pDS->CreateSoundBuffer(&desc, ppBuffer, NULL)) != 0;
}

// Copies size bytes of data into the buffer at the given offset.
// FUNCTION: CMR2 0x004a2210
BOOL Sound_CopyBufferData(IDirectSoundBuffer *pBuffer, DWORD offset, void *pData, DWORD size)
{
    void *p1;
    DWORD n1;
    void *p2;
    DWORD n2;

    if (pBuffer->Lock(offset, size, &p1, &n1, &p2, &n2, 0) == DS_OK) {
        if (p1 != NULL)
            memcpy(p1, pData, n1);
        if (p2 != NULL)
            memcpy(p2, (BYTE *)pData + n1, n2);
        if (pBuffer->Unlock(p1, n1, p2, n2) == DS_OK)
            return TRUE;
    }
    return FALSE;
}

// Builds the looping buffer of the slot from the part of the sample after
// the loop start.
// match 85%: below the 90% bar; kept as FUNCTION on purpose so reccmp measures it (see CONVENCIONES)
// FUNCTION: CMR2 0x004a24a0
void Sound_BuildSlotLoopBuffer(SoundSlot *pSlot)
{
    DSBCAPS caps;
    WAVEFORMATEX format;
    void *p1;
    DWORD n1;
    void *p2;
    DWORD n2;

    memset(&caps, 0, sizeof(caps));
    memset(&format, 0, sizeof(format));
    caps.dwSize = sizeof(caps);
    CSound::IsSoundCallSuccessful(pSlot->pBuffer->GetCaps(&caps));
    CSound::IsSoundCallSuccessful(pSlot->pBuffer->GetFormat(&format, sizeof(format), NULL));
    CSound::IsSoundCallSuccessful(pSlot->pBuffer->Lock(0, caps.dwBufferBytes, &p1, &n1, &p2, &n2, 0));
    if (Sound_CreatePcmSampleBuffer(g_pDirectSound, &pSlot->pLoopBuffer, format.nSamplesPerSec, format.wBitsPerSample,
                     format.nChannels, pSlot->is3D, n1 - pSlot->loopStart))
        Sound_CopyBufferData(pSlot->pLoopBuffer, 0, (BYTE *)p1 + pSlot->loopStart, n1 - pSlot->loopStart);
    CSound::IsSoundCallSuccessful(pSlot->pBuffer->Unlock(p1, n1, p2, n2));
    if (pSlot->is3D != 0 &&
        CSound::IsSoundCallSuccessful(pSlot->pLoopBuffer->QueryInterface(IID_IDirectSound3DBuffer, (void **)&pSlot->pLoop3DBuffer)))
        ((IDirectSound3DBuffer *)pSlot->pLoop3DBuffer)->SetMode(DS3DMODE_NORMAL, DS3D_DEFERRED);
}

// The scale factors of the logarithmic attenuation, from the original's block.
// GLOBAL: CMR2 0x00511418
extern const float g_floatOneOver65536 = 1.0f / 65536.0f;
// GLOBAL: CMR2 0x00511410
extern const double g_doubleMinus10 = -10.0;
// GLOBAL: CMR2 0x005113c0
extern const double g_double10 = 10.0;

// Applies the slot volume (scaled by the master volume) as a logarithmic
// attenuation in hundredths of a decibel.
// FUNCTION: CMR2 0x004a25f0
void Sound_ApplySlotVolumeAttenuation(SoundSlot *pSlot)
{
    int volume;
    int attenuation;

    volume = FTOI(int, X87S_MUL(X87S_MUL(X87S_FILD(float, Sound_GetMasterVolume()), X87S_LOAD(pSlot->volume)), g_floatOneOver65536));
    attenuation = DSBVOLUME_MIN -
                  FTOI(int, X87S_MUL(log((double)volume), g_doubleMinus10)) * abs(10000) / FTOI(int, X87S_MUL(log(CGraphics::m_65536), g_double10));
    CSound::IsSoundCallSuccessful(pSlot->pBuffer->SetVolume(attenuation));
    if (pSlot->pLoopBuffer != NULL)
        CSound::IsSoundCallSuccessful(pSlot->pLoopBuffer->SetVolume(attenuation));
}

// Gives the slot a buffer for its sample (a duplicate when the sample is
// already playing), sets it up and starts it.
// FUNCTION: CMR2 0x004a22c0
int Sound_StartSlotBuffer(SoundSlot *pSlot)
{
    IDirectSoundBuffer *pSource;
    SoundSlot *pOther;
    DWORD status;
    int flags;
    int shared;
    int i;

    i = 0;
    flags = 0;
    status = 0;
    pSource = g_soundBuffers[pSlot->sampleId];
    if (pSource == NULL)
        return 0;
    if (pSlot->loopCount != 0 && pSlot->loopStart == 0)
        flags = DSBPLAY_LOOPING;
    CSound::IsSoundCallSuccessful(pSource->GetStatus(&status));
    shared = 0;
    for (i = 0; i < 32; i++) {
        pOther = Sound_GetSlot(i);
        if (pOther != NULL && pOther->sampleId == pSlot->sampleId && pOther->id != pSlot->id) {
            shared = 1;
            break;
        }
    }
    if ((status & DSBSTATUS_PLAYING) || shared) {
        CSound::IsSoundCallSuccessful(g_pDirectSound->DuplicateSoundBuffer(g_soundBuffers[pSlot->sampleId], &pSlot->pBuffer));
        pSlot->ownsBuffer = 1;
    } else {
        pSlot->pBuffer = g_soundBuffers[pSlot->sampleId];
    }
    if (pSlot->is3D != 0) {
        if (pSlot->ownsBuffer != 0)
            pSlot->pBuffer->QueryInterface(IID_IDirectSound3DBuffer, (void **)&pSlot->p3DBuffer);
        else
            pSlot->p3DBuffer = (IDirectSoundBuffer *)g_sound3DBuffers[pSlot->sampleId];
    }
    if (pSlot->loopCount != 0 && pSlot->loopStart != 0)
        Sound_BuildSlotLoopBuffer(pSlot);
    Sound_ApplySlotVolumeAttenuation(pSlot);
    Sound_ApplySlotFrequency(pSlot);
    CSound::EnsureBufferPlaying(pSlot->pBuffer, flags);
    return 1;
}

// FUNCTION: CMR2 0x004a2690
void Sound_ApplySlotFrequency(SoundSlot *pSlot)
{
    if (pSlot->frequency < 100)
        pSlot->frequency = 100;
    if (pSlot->frequency > 100000)
        pSlot->frequency = 34464;
    CSound::IsSoundCallSuccessful(pSlot->pBuffer->SetFrequency(pSlot->frequency));
    if (pSlot->pLoopBuffer != NULL)
        CSound::IsSoundCallSuccessful(pSlot->pLoopBuffer->SetFrequency(pSlot->frequency));
}

// Size in bytes of the music streaming buffer (0x7f400 = 8 * 0xfe80), set by
// Sound_CreateMusicStreamingBuffer and used as the Lock length.
// GLOBAL: CMR2 0x005a271c
int g_musicStreamBufferBytes;
// The DirectSound device created by Sound_InitDevice; every sound buffer of
// the game is created from it.
// GLOBAL: CMR2 0x005a2844
IDirectSound *g_pDirectSound;


// Stops the slot's buffers and releases the looping ones.
// FUNCTION: CMR2 0x004a26f0
void Sound_StopSlotBuffers(SoundSlot *pSlot)
{
    DWORD status;

    if (pSlot->pBuffer == NULL)
        return;
    if (pSlot->looping != 0) {
        CSound::IsSoundCallSuccessful(pSlot->pLoopBuffer->Stop());
        status = 0;
        pSlot->pLoopBuffer->GetStatus(&status);
        if ((status & 1) == 0 && pSlot->pLoopBuffer != NULL) {
            if (pSlot->pLoopBuffer->Release() == 0)
                pSlot->pLoopBuffer = NULL;
        }
    }
    CSound::IsSoundCallSuccessful(pSlot->pBuffer->Stop());
    CSound::IsSoundCallSuccessful(pSlot->pBuffer->SetCurrentPosition(0));
    if (pSlot->ownsBuffer != 0 && pSlot->pBuffer != NULL) {
        if (pSlot->pBuffer->Release() == 0)
            pSlot->pBuffer = NULL;
    }
    if (pSlot->is3D != 0) {
        if (pSlot->ownsBuffer != 0 && pSlot->p3DBuffer != NULL) {
            if (pSlot->p3DBuffer->Release() == 0)
                pSlot->p3DBuffer = NULL;
        }
        if (pSlot->pLoop3DBuffer != NULL) {
            if (pSlot->pLoop3DBuffer->Release() == 0)
                pSlot->pLoop3DBuffer = NULL;
        }
    }
}

int Sound_FindFreeSlot(void);
unsigned int Sound_MakeHandle(unsigned int index, unsigned short serial);
int Sound_FindHandle(unsigned int handle);
void Sound_SetPan(unsigned int handle, int pan);

// Whether the system is Windows 98 / NT 5 or later.
// FUNCTION: CMR2 0x004b75c0
BOOL Sound_IsModernWindowsVersion(void)
{
    OSVERSIONINFOA info;

    info.dwOSVersionInfoSize = sizeof(info);
    if (GetVersionExA(&info) &&
        (info.dwMajorVersion > 4 || (info.dwMajorVersion == 4 && info.dwMinorVersion > 0)))
        return TRUE;
    return FALSE;
}

// Sets the volume of a playing sound.
// FUNCTION: CMR2 0x004b79a0
void Sound_SetPlayingSlotVolume(unsigned int handle, int volume)
{
    int index;

    index = Sound_FindHandle(handle);
    if (index != -1 && CSound::m_soundSlots[index]->volume != volume) {
        CSound::m_soundSlots[index]->volume = volume;
        Sound_ApplySlotVolumeAttenuation(CSound::m_soundSlots[index]);
    }
}

// Starts a sound: takes a free slot, fills it and plays it. Returns the slot
// handle, or -1 when no slot is free or the sample cannot be played.
// FUNCTION: CMR2 0x004b7790
int Sound_PlaySampleWithParameters(unsigned short id, int volume, int frequency, int loopStart, int loops, int is3D)
{
    int index;
    unsigned int handle;

    index = Sound_FindFreeSlot();
    if (index == -1 || id >= 200)
        return -1;
    handle = Sound_MakeHandle(index, id);
    memset(CSound::m_soundSlots[index] = (SoundSlot *)CFileBuffer::AllocateLockedBuffer(sizeof(SoundSlot)), 0,
           sizeof(SoundSlot));
    CSound::m_soundSlots[index]->sampleId = id;
    CSound::m_soundSlots[index]->id = index;
    CSound::m_soundSlots[index]->handle = handle;
    CSound::m_soundSlots[index]->loopCount = loops;
    CSound::m_soundSlots[index]->is3D = is3D;
    CSound::m_soundSlots[index]->loopStart = loopStart;
    CSound::m_soundSlots[index]->looping = loopStart != 0;
    CSound::m_soundSlots[index]->volume = volume;
    CSound::m_soundSlots[index]->frequency = frequency;
    if (!Sound_StartSlotBuffer(CSound::m_soundSlots[index])) {
        CFileBuffer::FreeGenericFileBuffer(CSound::m_soundSlots[index]);
        CSound::m_soundSlots[index] = NULL;
        return -1;
    }
    Sound_SetPlayingSlotVolume(handle, volume);
    Sound_SetPan(handle, frequency);
    return handle;
}

// GLOBAL: CMR2 0x005210f4
int g_soundMasterVolume = 0x10000;
// GLOBAL: CMR2 0x006e0ef0
int g_soundSampleCount;

int Sound_IsSlotPlayingOrPending(SoundSlot *pSlot);
int Sound_FindHandle(unsigned int handle);
void Sound_StopSlotBuffers(SoundSlot *pSlot);
void Sound_ApplySlotFrequency(SoundSlot *pSlot);

// FUNCTION: CMR2 0x004b7610
SoundSlot *Sound_GetSlot(int index)
{
    return CSound::m_soundSlots[index];
}

void Sound_FreeAll(void);
void Sound_ReleaseSampleBuffers(int sample);

// Frees every loaded sound and releases the samples from index first on.
// GLOBAL: CMR2 0x005210f8
char g_strFailedToLoad[20] = "Failed to load \"%s\"";

int Sound_ShutdownSystem(void);

// Starts the sound system: clears the sound slots, creates the DirectSound
// device and registers the shutdown callback.
// FUNCTION: CMR2 0x004b7650
BOOL Sound_Init(int sampleRate, int channels, int bits, int unused)
{
    int i;

    if (CSound::m_soundSystemReady != 0)
        return FALSE;
    g_soundMasterVolume = 0x10000;
    for (i = 0; i < 32; i++)
        CSound::m_soundSlots[i] = NULL;
    if (!Sound_InitDevice(sampleRate, channels, bits, unused))
        return FALSE;
    CGame::RegisterCallback(Sound_ShutdownSystem, NULL);
    CSound::m_soundSystemReady = 1;
    return TRUE;
}

// Loads a sample into the next slot (at most 200).
// FUNCTION: CMR2 0x004b76c0
BOOL Sound_LoadSample(char *name, BYTE flags, GenericFile *pFile)
{
    char message[260];

    if (CSound::m_soundSystemReady == 0 || (unsigned int)g_soundSampleCount >= 200)
        return FALSE;
    if (Sound_LoadWave(name, flags, pFile)) {
        g_soundSampleCount++;
        return TRUE;
    }
    // the original formats an error message nobody reads
    sprintf(message, g_strFailedToLoad, name);
    return FALSE;
}

// FUNCTION: CMR2 0x004b7740
void Sound_FreeSamplesFromIndex(int first)
{
    int count = g_soundSampleCount;

    if (CSound::m_soundSystemReady) {
        Sound_FreeAll();
        for (; first < g_soundSampleCount; first++) {
            Sound_ReleaseSampleBuffers(first);
            count--;
        }
        g_soundSampleCount = count;
    }
}

// FUNCTION: CMR2 0x004b7780
int Sound_GetLoadedSampleCount(void)
{
    return g_soundSampleCount;
}

// FUNCTION: CMR2 0x004b78a0
int Sound_IsPlaying(unsigned int handle)
{
    int index = Sound_FindHandle(handle);
    if (index != -1)
        return Sound_IsSlotPlayingOrPending(CSound::m_soundSlots[index]);
    return 0;
}

// FUNCTION: CMR2 0x004b78d0
void Sound_Free(unsigned int handle)
{
    int index = Sound_FindHandle(handle);
    if (index != -1) {
        Sound_StopSlotBuffers(CSound::m_soundSlots[index]);
        CFileBuffer::FreeGenericFileBuffer(CSound::m_soundSlots[index]);
        CSound::m_soundSlots[index] = NULL;
    }
}

// FUNCTION: CMR2 0x004b7910
void Sound_FreeAll(void)
{
    SoundSlot **pp = CSound::m_soundSlots;

    do {
        if (*pp != NULL) {
            Sound_StopSlotBuffers(*pp);
            CFileBuffer::FreeGenericFileBuffer(*pp);
            *pp = NULL;
        }
        pp++;
    } while ((INT_PTR)pp < (INT_PTR)(CSound::m_soundSlots + 32));
}

// FUNCTION: CMR2 0x004b7940
int Sound_GetSampleCount(void)
{
    return g_soundSampleCount;
}

// FUNCTION: CMR2 0x004b7990
int Sound_GetMasterVolume(void)
{
    return g_soundMasterVolume;
}

// FUNCTION: CMR2 0x004b79e0
void Sound_SetPan(unsigned int handle, int pan)
{
    int index = Sound_FindHandle(handle);
    if (index != -1) {
        CSound::m_soundSlots[index]->frequency = pan;
        Sound_ApplySlotFrequency(CSound::m_soundSlots[index]);
    }
}

// FUNCTION: CMR2 0x004b7a10
int Sound_GetVolume(unsigned int handle)
{
    int index = Sound_FindHandle(handle);
    if (index != -1)
        return CSound::m_soundSlots[index]->volume;
    return 0;
}

// FUNCTION: CMR2 0x004b7a70
int Sound_FindFreeSlot(void)
{
    int i;
    SoundSlot **pp;

    for (i = 0, pp = CSound::m_soundSlots; (INT_PTR)pp < (INT_PTR)(CSound::m_soundSlots + 32); pp++, i++) {
        if (*pp == NULL)
            return i;
    }
    return -1;
}

// FUNCTION: CMR2 0x004b7a90
unsigned int Sound_MakeHandle(unsigned int index, unsigned short serial)
{
    return (serial & 0xffff) << 8 | index & 0x3f;
}

// FUNCTION: CMR2 0x004b7ab0
int Sound_FindHandle(unsigned int handle)
{
    if ((int)handle >= 0 && CSound::m_soundSlots[handle & 0x3f] != NULL &&
        CSound::m_soundSlots[handle & 0x3f]->handle == handle)
        return handle & 0x3f;
    return -1;
}

// FUNCTION: CMR2 0x004a1d00
IDirectSound *Sound_GetSampleTableState(void)
{
    return g_pDirectSound;
}

// FUNCTION: CMR2 0x004a3180
void Sound_ClearMusicPauseFlag(void)
{
    if (CSound::m_musicStreamReady != 0)
        CSound::m_musicPaused = 0;
}

// FUNCTION: CMR2 0x004a3240
void Sound_NoOpMusicCallback(INT_PTR unused)
{
}


// Sets the master volume (0..1) and re-applies it to every sound slot.
// FUNCTION: CMR2 0x004b7950
void Sound_SetMasterVolume(int volume)
{
    SoundSlot **ppSlot;

    if (volume >= 0 && volume <= 0x10000)
        g_soundMasterVolume = volume;
    ppSlot = CSound::m_soundSlots;
    do {
        if (*ppSlot != NULL)
            Sound_ApplySlotVolumeAttenuation(*ppSlot);
        ppSlot++;
    } while ((INT_PTR)ppSlot < (INT_PTR)(CSound::m_soundSlots + 32));
}

// Releases the (3D) buffers of a sample.
// FUNCTION: CMR2 0x004a1d10
void Sound_ReleaseSampleBuffers(int sample)
{
    if (g_soundBuffers[sample] != NULL) {
        if (g_soundBuffers[sample]->Release() == 0)
            g_soundBuffers[sample] = NULL;
    }
    if (g_sound3DBuffers[sample] != NULL) {
        if (g_sound3DBuffers[sample]->Release() == 0)
            g_sound3DBuffers[sample] = NULL;
    }
}

// IDirectSound3DListener of the primary buffer (QueryInterface), stored as a
// buffer pointer; released by Sound_ReleaseDirectSoundResources.
// GLOBAL: CMR2 0x005a2848
IDirectSoundBuffer *g_pPrimary3DListener;
// The primary buffer's 3D listener exists (set in Sound_InitDevice, cleared
// when the DirectSound resources are released).
// GLOBAL: CMR2 0x005a284c
int g_sound3DListenerReady;

int Sound_GetLoadedSampleCount(void);

// Releases every sample buffer, the primary buffer and DirectSound itself.
// FUNCTION: CMR2 0x004a2830
void Sound_ReleaseDirectSoundResources(void)
{
    int i;

    for (i = 0; i < Sound_GetLoadedSampleCount(); i++) {
        if (g_soundBuffers[i] != NULL && g_soundBuffers[i]->Release() == 0)
            g_soundBuffers[i] = NULL;
        if (g_sound3DBuffers[i] != NULL && g_sound3DBuffers[i]->Release() == 0)
            g_sound3DBuffers[i] = NULL;
    }
    if (g_pPrimary3DListener != NULL && g_pPrimary3DListener->Release() == 0)
        g_pPrimary3DListener = NULL;
    if (g_pDirectSound != NULL && g_pDirectSound->Release() == 0)
        g_pDirectSound = NULL;
    g_sound3DListenerReady = 0;
}

// Creates the shared 16-bit stereo 44.1 kHz streaming buffer.
// FUNCTION: CMR2 0x004a2a20
BOOL Sound_CreateMusicStreamingBuffer(void)
{
    WAVEFORMATEX format;
    DSBUFFERDESC desc;

    g_musicStreamBufferBytes = 0x7f400;
    memset(&desc, 0, sizeof(desc));
    format.cbSize = 0;
    desc.lpwfxFormat = &format;
    desc.dwBufferBytes = 0x7f400;
    desc.dwSize = sizeof(desc);
    desc.dwFlags = DSBCAPS_GETCURRENTPOSITION2 | DSBCAPS_CTRLVOLUME;
    format.wFormatTag = WAVE_FORMAT_PCM;
    format.nChannels = 2;
    format.nSamplesPerSec = 44100;
    format.nBlockAlign = 4;
    format.nAvgBytesPerSec = 176400;
    format.wBitsPerSample = 16;
    return CSound::IsSoundCallSuccessful(g_pDirectSound->CreateSoundBuffer(&desc, &CSound::m_pDirectSoundBuffer, NULL)) != 0;
}

void Sound_ReleaseDirectSoundResources(void);

// Shuts the sound system down (registered callback of 0x4b7650).
// FUNCTION: CMR2 0x004b7ae0
int Sound_ShutdownSystem(void)
{
    Sound_FreeAll();
    Sound_SetMasterVolume(0);
    Sound_ReleaseDirectSoundResources();
    g_soundSampleCount = 0;
    CSound::m_soundSystemReady = 0;
    return 1;
}

// Restarts the music stream after the Direct3D device is created: reopens
// the file at m_musicPath, re-applies the music volume and starts playback.
// FUNCTION: CMR2 0x004a2ba0
void Sound_RestartMusicAfterDeviceCreation(void)
{
    if (CSound::m_musicCloseCallbackRegistered) {
        CSound::OpenStreamingMusicFile(CSound::m_musicPath);
        CSound::SetMusicStreamVolume(CGameInfo::GetMasterSoundVolume());
        Sound_StartLoopingMusicStream(1);
    }
}


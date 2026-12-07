#include "SavedGame.h"
#include "ChampionshipDriver.h"
#include "FileBuffer.h"
#include "GenericFileLoader.h"
#include "Game.h"
#include "Graphics.h"
#include "InstallInfo.h"
#include "main.h"
#include "BFL.h"

#include <stdio.h>
#include "zlib/zlib.h"

char CFileBuffer::m_gzOpenMode[4] = "rb"; // gzopen mode
int CFileBuffer::m_gzOpenRetries;
int CFileBuffer::m_fileReadRetries;

// FUNCTION: CMR2 0x004aad70
void *CFileBuffer::AllocateLockedBuffer(size_t iSize)
{
    HANDLE handle;
    void *buffer;

    handle = GlobalAlloc(0x42, iSize);
    buffer = GlobalLock(handle);
    return buffer;
}

// FUNCTION: CMR2 0x004aad90
void *CFileBuffer::ReallocateLockedBuffer(void *buffer, size_t iSize)
{
    HGLOBAL handle;
    UINT flags;

    if (buffer != NULL)
    {
        handle = GlobalHandle(buffer);
        GlobalUnlock(handle);
        flags = 0;
        handle = GlobalReAlloc(GlobalHandle(buffer), iSize, flags);
        return GlobalLock(handle);
    }

    handle = AllocateLockedBuffer(iSize);
    return handle;
}

// match 76%: below the 90% bar; kept as FUNCTION on purpose so reccmp measures it (see CONVENCIONES)
// FUNCTION: CMR2 0x004aa220
void *CFileBuffer::GetGenericFileBuffer(char *fileName, BOOL isLocalFile)
{
    // isLocalFile is basically is it on the HDD? this function is called by loadnetworkleaderboards,loadcontrollerconfig,etc. with param2 as 1
    void *pGzFile, *lpBuffer;
    BFLHeader pFileHeaderOut;
    DWORD fileAttributes, fileSize, fileSizeRead;
    size_t iHeaderSize;
    BOOL bIsBFL;
    HANDLE hFile;
    char _fileName[MAX_PATH];
    // Graphics *pGraphics;
    IDirectDraw7 *pDD7;

    lpBuffer = NULL;
    bIsBFL = FALSE;
    sprintf(_fileName, fileName);

    pGzFile = gzopen(_fileName, m_gzOpenMode);
    if (!pGzFile)
    {
        if (!isLocalFile && g_pGraphics && g_pGraphics->pDD7 != NULL)
        {
            // an install/CD file: ask for the CD until it can be opened
            g_pGraphics->pDD7->FlipToGDISurface();
            ShowCursor(TRUE);

            do
            {
                if (CInstallInfo::ShowNoCDErrorMessage())
                    pGzFile = gzopen(_fileName, m_gzOpenMode);
            } while (!pGzFile);

            ShowCursor(FALSE);
            ShowWindow(CMain::m_hWndList[CMain::m_hWndIx], SW_RESTORE);
        }
        else
        {
            if (g_pGraphics && g_pGraphics->pDD7)
                g_pGraphics->pDD7->FlipToGDISurface();

            // make sure file exists
            fileAttributes = GetFileAttributesA(_fileName);
            if (fileAttributes == -1)
                return NULL;

            // retry counter; the original discards the retry's result and
            // carries on with the failed handle (gzread then fails and it
            // falls back to CreateFileA below)
            if (++m_gzOpenRetries < 50)
                GetGenericFileBuffer(fileName, isLocalFile);
            else
                return NULL;
        }
    }

    // check if its a BFL
    iHeaderSize = gzread(pGzFile, &pFileHeaderOut, 8);
    if (iHeaderSize == 8U && pFileHeaderOut.ident[0] == 0x43 && pFileHeaderOut.ident[1] == 0x4d && pFileHeaderOut.ident[2] == 0x50 && pFileHeaderOut.ident[3] == 0x52)
    {
        if (pFileHeaderOut.archiveSize == INVALID_FILE_SIZE)
            return NULL;

        lpBuffer = AllocateLockedBuffer(pFileHeaderOut.archiveSize);
        CGenericFileLoader::m_fileSize = pFileHeaderOut.archiveSize;
        gzread(pGzFile, lpBuffer, pFileHeaderOut.archiveSize);
        bIsBFL = TRUE;
    }

    gzclose(pGzFile);

    if (!bIsBFL)
    {
        hFile = CreateFileA(_fileName, GENERIC_READ, 1, NULL, 3, FILE_ATTRIBUTE_NORMAL, NULL);
        if (hFile == INVALID_HANDLE_VALUE)
        {
            if (g_pGraphics && g_pGraphics->pDD7)
                g_pGraphics->pDD7->FlipToGDISurface();

            fileAttributes = GetFileAttributesA(_fileName);
            if (fileAttributes == -1)
                return NULL;

            // another retry counter?
            // i swear this needs to return but the original asm doesn't have a huge RET block here
            // whereas the new ASM does if this returns. returning here makes way more sense though
            if (50 > ++m_fileReadRetries)
                return GetGenericFileBuffer(_fileName, isLocalFile);
            else
                return NULL;
        }

        fileSize = GetFileSize(hFile, NULL);
        CGenericFileLoader::m_fileSize = fileSize;

        if (fileSize == INVALID_FILE_SIZE)
            return NULL;

        lpBuffer = AllocateLockedBuffer(fileSize);
        ReadFile(hFile, lpBuffer, fileSize, &fileSizeRead, NULL);
        if (fileSizeRead != fileSize)
            return NULL;

        CloseHandle(hFile);
    }

    return lpBuffer;
}

// FUNCTION: CMR2 0x004aade0
void CFileBuffer::FreeGenericFileBuffer(void *buffer)
{
    HANDLE handle;

    handle = GlobalHandle(buffer);
    GlobalUnlock(handle);
    handle = GlobalHandle(buffer);
    GlobalFree(handle);
}

// GLOBAL: CMR2 0x00531650
int g_profileFileCount;
// One value per player, cleared by RallyData_ResetSavedPlayerRecords
// GLOBAL: CMR2 0x00531654
int g_profileLastUsedFrame[4];
// GLOBAL: CMR2 0x00531764
DriverProfileIdentifier *g_pProfileIdentifiers;
// CMR2 0x00818cd0: generic file load flag, cleared together with the load counter
// GLOBAL: CMR2 0x00818cd0
BYTE g_genericFileLoaded;

// GLOBAL: CMR2 0x00525258
char g_strPpsPathFormat[32] = "%s\\pps\\%s%.2d%.2d%.2d%.2d.pps";
// GLOBAL: CMR2 0x00818acc
char g_ppsPath[260];

extern ChampionshipDriver g_saveCarRecords[8];
extern BYTE g_saveDirty[8];
extern DriverProfile g_saveProfiles[4];
extern SaveSlot g_saveSlots[16];

#define SLOT(i) (g_saveSlots[i])

// Builds the path of a player profile save: <hd>\pps\<name><date>.pps.
// The packed dword after the 4-byte name holds the date fields.
// FUNCTION: CMR2 0x004eb2e0
char *Profile_BuildSavePath(char *pName)
{
    unsigned int packed = *(unsigned int *)(pName + 4);

    // the original passes one value more than the format uses
    sprintf(g_ppsPath, g_strPpsPathFormat, CInstallInfo::GetGameHDPath(), pName,
            packed >> 0x10 & 0x1f, packed >> 8 & 0xf, packed & 0xff, packed >> 0xc & 0xf,
            packed >> 0x16 & 0x3f);
    return g_ppsPath;
}

// Writes a 0x650-byte player profile to its .pps file.
// FUNCTION: CMR2 0x004eb340
BYTE Profile_WriteSaveFile(int unused, BYTE *pProfile)
{
    char *path = Profile_BuildSavePath((char *)pProfile + 0x10);

    CInstallInfo::WriteFileToDisk(path, 0, pProfile, 0x650);
    return 1;
}

// FUNCTION: CMR2 0x004eb450
BYTE *Profile_GetFileIdentifier(int index)
{
    return (BYTE *)&g_pProfileIdentifiers[index];
}

// Saves the profiles whose name has just been edited, clearing the dirty flag
// of the ones written; returns whether all of them were saved. Profiles with
// bit 0x200000 set are left alone.
// FUNCTION: CMR2 0x004eb3e0
bool Profile_SaveEditedNames(void)
{
    bool saved = true;
    int i;

    for (i = 0; i < 4; i++) {
        if ((g_saveProfiles[i].identifier.flags & 0x200000) == 0 &&
            g_saveProfiles[i].identifier.name[0] != 0 && g_saveDirty[i] != 0) {
            BYTE result = Profile_WriteSaveFile(0, (BYTE *)&g_saveProfiles[i]);
            if (result != 0)
                g_saveDirty[i] = 0;
            if (saved && result != 0)
                saved = true;
            else
                saved = false;
        }
    }
    return saved;
}

// FUNCTION: CMR2 0x004eb440
int Profile_GetFileCount(void)
{
    return g_profileFileCount;
}

// Saves every player profile marked dirty (unless it has flag 0x200000).
// FUNCTION: CMR2 0x004eb470
void Profile_SaveDirtyRecords(void)
{
    BYTE *pProfile;
    int i;

    for (i = 0; i < 4; i++) {
        if ((g_saveProfiles[i].identifier.flags & 0x200000) == 0 && g_saveDirty[i] != 0) {
            Profile_WriteSaveFile(0, (BYTE *)&g_saveProfiles[i]);
            g_saveDirty[i] = 0;
        }
    }
}

// FUNCTION: CMR2 0x004eb4b0
void *Profile_ReadLocalFile(char *fileName, int unused)
{
    return CFileBuffer::GetGenericFileBuffer(fileName, 1);
}

void RallyData_ValidateIndex(INT_PTR index);
void Profile_AssignAvailableCategory(int index, int profile);
void Profile_ResetCategoryData(int index);

// Loads the .pps profile named by slot `fileSlot` and, when its name and id
// dword match one of the four stored player records, copies the record over
// that profile and links the record to it; otherwise the record is moved to
// the free category 0xf. Returns 1, or 0 when the file cannot be loaded.
// FUNCTION: CMR2 0x004eb4c0
BYTE Profile_LoadAndLinkSavedRecord(int recordIndex, int fileSlot)
{
    DriverProfile *pBuffer;
    unsigned int diff;
    int i;

    RallyData_ValidateIndex(recordIndex);
    pBuffer = (DriverProfile *)Profile_ReadLocalFile((char *)Profile_BuildSavePath((char *)&g_pProfileIdentifiers[fileSlot]), 0);
    if (pBuffer != NULL) {
        pBuffer->options &= 0xffff807f;
        for (i = 0; i < 4; i++) {
            if (strcmp(g_saveProfiles[i].identifier.name, pBuffer->identifier.name) == 0) {
                diff = pBuffer->identifier.flags ^ g_saveProfiles[i].identifier.flags;
                if ((diff & 0x1f0f00) == 0 && (char)diff == 0 && (diff & 0xfc0f000) == 0)
                    goto matched;
            }
        }
notfound:
        SLOT(recordIndex).category = 0xf;
        Profile_AssignAvailableCategory(recordIndex, -1);
        Profile_ResetCategoryData(recordIndex);
found:
        memcpy(&g_saveProfiles[SLOT(recordIndex).category], pBuffer, sizeof(DriverProfile));
        g_saveProfiles[SLOT(recordIndex).category].identifier.counters[2] = 0;
        g_saveProfiles[SLOT(recordIndex).category].identifier.counters[1] = 0;
        g_saveProfiles[SLOT(recordIndex).category].identifier.counters[0] = 0;
        SLOT(recordIndex).car = g_saveProfiles[SLOT(recordIndex).category].options & 0x1f;
        SLOT(recordIndex).bit25 = (g_saveProfiles[SLOT(recordIndex).category].options & 0x40) >> 6;
        SLOT(recordIndex).seconds = 0;
        SLOT(recordIndex).bit13 = 1;
        SLOT(recordIndex).time = 0;
        SLOT(recordIndex).bits22 = 0;
        CFileBuffer::FreeGenericFileBuffer(pBuffer);
        return 1;
matched:
        // the search loop's result: a match at a valid index, else the not-found path
        if (i == 0xffffffff)
            goto notfound;
        SLOT(recordIndex).category = i;
        goto found;
    }
    return 0;
}

// Resets record `index` of the 0x531350 table to category 0xf, clearing bit 0x2000.
// FUNCTION: CMR2 0x004ebe80
void Profile_ResetRecordCategory(int index)
{
    unsigned int value = *(unsigned int *)&g_saveSlots[index];
    unsigned int *pRecord = (unsigned int *)&g_saveSlots[index];
    if ((value & 0x3c0000) != 0x3c0000)
        *pRecord = value & 0xffffdfff | 0x3c0000;
}

// FUNCTION: CMR2 0x004ebec0
void Profile_ResetAllRecordCategories(void)
{
    int i;

    i = 0;
    do {
        Profile_ResetRecordCategory(i);
        i++;
    } while (i < 0x10);
}

void RallyData_ValidateIndex(INT_PTR index);
void RallyData_SetPlayerDefaultCarSetup(int player);

// Gives record `index` a profile (category) unless it has one: `profile`
// if given; otherwise the first free profile no earlier record uses; else
// the free profile with the lowest age, or when they all have the same age
// the one unused for longest.
// match 51%: below the 90% bar; kept as FUNCTION on purpose so reccmp measures it (see CONVENCIONES)
// FUNCTION: CMR2 0x004eb860
void Profile_AssignAvailableCategory(int index, int profile)
{
    unsigned int *pRecord;
    unsigned int flags;
    unsigned int age;
    unsigned int minAge;
    unsigned int firstAge;
    unsigned int best;
    unsigned int now;
    int free[4];
    int count;
    int chosen;
    int c;
    int i;
    SaveSlot *pRec;
    char allSame;

    RallyData_ValidateIndex(index);
    pRecord = (unsigned int *)&g_saveSlots[index];
    if ((*pRecord & 0x3c0000) != 0x3c0000)
        return;
    if (profile != -1) {
        flags = g_saveProfiles[profile].options;
        *pRecord = ((flags & 0x40) << 1 | profile & 0xf) << 0x12 | *pRecord & 0xfdc3ffc0 | flags & 0x1f;
        return;
    }
    for (c = 0; c < 4; c++) {
        if (g_saveProfiles[c].identifier.name[0] == 0 || (g_saveProfiles[c].identifier.flags & 0x200000))
            break;
    }
    if (c < 4 && c != -1) {
        for (i = 0; i < index; i++) {
            if ((g_saveSlots[i].category) == (unsigned int)c)
                c = -1;
        }
        if (c != -1) {
            chosen = c;
            goto assign;
        }
    }
    count = 0;
    for (c = 0; c < 4; c++) {
        free[count] = -1;
        for (pRec = g_saveSlots; pRec < g_saveSlots + 16; pRec++) {
            if (pRec->category == (unsigned int)c)
                break;
        }
        if (pRec >= g_saveSlots + 16) {
            free[count] = c;
            count++;
        }
    }
    minAge = 0xff;
    allSame = 1;
    firstAge = g_saveProfiles[free[0]].options >> 7 & 0xff;
    chosen = index;
    for (i = 0; i < count; i++) {
        age = g_saveProfiles[free[i]].options >> 7 & 0xff;
        if (firstAge != age)
            allSame = 0;
        if (minAge >= age) {
            minAge = age;
            chosen = free[i];
        }
    }
    now = CMain::GetFrameDelta();
    if (allSame) {
        best = 0;
        for (i = 0; i < count; i++) {
            if (best <= now - g_profileLastUsedFrame[free[i]]) {
                best = now - g_profileLastUsedFrame[free[i]];
                chosen = free[i];
            }
        }
    }
assign:
    *pRecord = (*pRecord & 0xffc3ffff) | (chosen & 0xf) << 0x12;
    g_profileLastUsedFrame[*pRecord >> 0x12 & 0xf] = CMain::GetFrameDelta();
}

// Clears the profile of record `index`'s category back to a new profile.
// FUNCTION: CMR2 0x004ebf20
void Profile_ResetCategoryData(int index)
{
    unsigned int category;

    RallyData_ValidateIndex(index);
    category = g_saveSlots[index].category;
    memset(&g_saveProfiles[category], 0, sizeof(DriverProfile));
    g_saveProfiles[category].car = 4;
    g_saveProfiles[category].identifier.flags =
        (g_saveProfiles[category].identifier.flags & 0xffe1f17e) | 0x1017e;
    g_saveProfiles[category].options |= 0x20;
    g_saveProfiles[category].awards = 0xf11;
    g_saveProfiles[category].hudFlags = (g_saveProfiles[category].hudFlags & 0xfc) | 0x3c;
    RallyData_SetPlayerDefaultCarSetup(index);
    g_saveDirty[(g_saveSlots[index].category)] = 0;
}

// Reads the profile file and copies its identifier (offset 0x10) into *pOut.
// FUNCTION: CMR2 0x004ebee0
BYTE Profile_ReadFileIdentifier(DriverProfileIdentifier *pOut, char *fileName)
{
    void *pBuffer;

    pBuffer = CFileBuffer::GetGenericFileBuffer(fileName, 1);
    if (pBuffer != NULL) {
        *pOut = ((DriverProfile *)pBuffer)->identifier;
        CFileBuffer::FreeGenericFileBuffer(pBuffer);
        return TRUE;
    }
    return FALSE;
}


// Releases the current generic file buffer and resets the load state.
// FUNCTION: CMR2 0x004eb6d0
char Profile_ReleaseLoadBuffer(void)
{
    if (g_pProfileIdentifiers != NULL) {
        CFileBuffer::FreeGenericFileBuffer(g_pProfileIdentifiers);
        g_pProfileIdentifiers = NULL;
    }
    g_profileFileCount = 0;
    g_genericFileLoaded = 0;
    return 1;
}

// GLOBAL: CMR2 0x00525278
char g_strPpsPattern[8] = "*.pps";
// GLOBAL: CMR2 0x00525280
char g_strPpsDirFormat[8] = "%s\\pps\\";

// Rebuilds the player-profile file list: enters <hd>\pps, scans *.pps and
// appends one 12-byte date block per file (the buffer grows by 12 bytes each time).
// FUNCTION: CMR2 0x004eb700
void Profile_RebuildFileList(void)
{
    WIN32_FIND_DATAA find;
    char oldDir[260];
    char ppsDir[260];
    HANDLE hFind;
    char found;

    if (g_genericFileLoaded == 0) {
        g_genericFileLoaded = 1;
        CGame::RegisterCallback((void *)Profile_ReleaseLoadBuffer, NULL);
    }
    if (g_pProfileIdentifiers != NULL) {
        CFileBuffer::FreeGenericFileBuffer(g_pProfileIdentifiers);
        g_pProfileIdentifiers = NULL;
    }
    g_profileFileCount = 0;
    GetCurrentDirectoryA(260, oldDir);
    sprintf(ppsDir, g_strPpsDirFormat, CInstallInfo::GetGameHDPath());
    if (SetCurrentDirectoryA(ppsDir) != 0 &&
        (hFind = FindFirstFileA(g_strPpsPattern, &find)) != INVALID_HANDLE_VALUE) {
        g_pProfileIdentifiers = (DriverProfileIdentifier *)CFileBuffer::ReallocateLockedBuffer(
            g_pProfileIdentifiers, (g_profileFileCount * 3 + 3) * 4);
        found = Profile_ReadFileIdentifier(&g_pProfileIdentifiers[g_profileFileCount],
                             find.cFileName);
        if (found != 0)
            g_profileFileCount++;
        while (FindNextFileA(hFind, &find) != 0) {
            g_pProfileIdentifiers = (DriverProfileIdentifier *)CFileBuffer::ReallocateLockedBuffer(
                g_pProfileIdentifiers, (g_profileFileCount * 3 + 3) * 4);
            found = Profile_ReadFileIdentifier(&g_pProfileIdentifiers[g_profileFileCount],
                                 find.cFileName);
            if (found != 0)
                g_profileFileCount++;
        }
        FindClose(hFind);
    }
    SetCurrentDirectoryA(oldDir);
}

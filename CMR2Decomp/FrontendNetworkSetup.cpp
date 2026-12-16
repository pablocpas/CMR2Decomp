#include "SavedGame.h"
#include "ChampionshipDriver.h"
#include "Frontend.h"
#include "FloatToInt.h"
#include "Game.h"
#include "GameInfo.h"
#include "RallyData.h"
#include "Graphics.h"
#include "Input.h"
#include "Font.h"
#include "GenericFileLoader.h"
#include <string.h>
#include <stdio.h>
#include "FrontendMenus.h"
#include "InstallInfo.h"
#include "Sprite.h"
#include "RegKey.h"
#include "FixedPoint.h"
#include <stdlib.h>
#include <stddef.h>
#include "FrontendDraw.h"
#include "Sound.h"
#include "main.h"
#include "NetworkLeaderboards.h"
#include "NetPlayers.h"
#include "FileBuffer.h"
#include "RecordBits.h"
#include "StageInfo.h"

extern int g_setupRouteIndex;

extern int g_setupSelectedRouteIds[4];

void FrontendNetwork_DrainMessageQueue(void);

extern char g_stageNumberFormat[];

extern char g_strFlagSS[4];

extern int g_setupRouteTextIds[4];

extern char g_stageNumberTexts[0x24];

void RallyData_RebuildDistinctValueList(void);

int RallyData_GetDistinctValueCount(void);

BYTE *RallyData_GetDistinctValueList(void);

// Refreshes the "car setup" network menu: rebuilds the transmission item, its
// range and the list of available gearbox types.
// FUNCTION: CMR2 0x004ee170
void FrontendMenu_UpdateNetworkCarSetup(Menu *pMenu)
{
    unsigned int *pFlags;
    int max;
    int level;
    unsigned int mask;
    BYTE bits;
    int count;
    int n;
    int i;
    char *pDest;
    int *pList;

    pFlags = CGameInfo::GetGameInfoField9CAddress();
    max = Menu_GetItem(pMenu, 0)->max;
    if (max != g_setupRouteIndex) {
        Menu_GetItem(pMenu, 2)->max = 0;
        g_setupRouteIndex = max;
    }
    if (CGameInfo::IsRecordFlagSet(0xd) == 0) {
        level = max + 1;
        count = 1;
        if ((int)(*pFlags >> 8 & 0xf) >= level)
            count = 4;
        if ((int)(*pFlags >> 0xc & 0xf) >= level)
            count = 8;
        if ((*pFlags & 1) != 0 && (int)(*pFlags >> 0x10 & 0xf) >= level)
            count = 10;
    } else {
        count = 10;
    }
    for (i = 0; i < count; i++)
        sprintf(&g_stageNumberTexts[i * 3], g_stageNumberFormat, i + 1);
    sprintf(&g_stageNumberTexts[i * 3], g_strFlagSS);
    if (!(CGameInfo::IsRecordFlagSet(0xd) == 0)) {
        count = (max % 2 != 0) + 10;
    } else {
        if (max % 2 != 0) {
            if (((1 << ((max + 1) / 2 - 1)) & pFlags[1] & 0x1f) != 0 ||
                ((BYTE)(pFlags[1] >> 5 & 0x1f) & (1 << ((max + 1) / 2 - 1))) != 0 ||
                ((BYTE)(pFlags[1] >> 10 & 0x1f) & (1 << ((max + 1) / 2 - 1))) != 0)
                count++;
        }
    }
    Menu_GetItem(pMenu, 1)->min = (char)count;
    if (Menu_GetItem(pMenu, 1)->max >= Menu_GetItem(pMenu, 1)->min)
        Menu_GetItem(pMenu, 1)->max = Menu_GetItem(pMenu, 1)->min - 1;
    if ((Menu_GetItem(pMenu, 1)->min == 5 && Menu_GetItem(pMenu, 1)->max == 4) ||
        (Menu_GetItem(pMenu, 1)->min == 9 && Menu_GetItem(pMenu, 1)->max == 8) ||
        (Menu_GetItem(pMenu, 1)->min == 0xb && Menu_GetItem(pMenu, 1)->max == 0xa))
        Menu_GetItem(pMenu, 2)->enabled = 0;
    else
        Menu_GetItem(pMenu, 2)->enabled = 1;
    RallyData_SetCountrySelectionBits((BYTE)max);
    RallyData_RebuildDistinctValueList();
    n = RallyData_GetDistinctValueCount();
    pList = (int *)RallyData_GetDistinctValueList();
    g_setupRouteTextIds[0] = 0x156;
    g_setupSelectedRouteIds[0] = -1;
    if (n <= 3) {
        Menu_GetItem(pMenu, 2)->min = (char)n + 1;
        for (i = 0; i < n; i++) {
            g_setupRouteTextIds[i + 1] = pList[i] + 0x157;
            g_setupSelectedRouteIds[i + 1] = pList[i];
        }
    } else {
        Menu_GetItem(pMenu, 2)->min = 4;
        i = n / 2;
        g_setupRouteTextIds[1] = pList[0] + 0x157;
        g_setupSelectedRouteIds[1] = pList[0];
        g_setupRouteTextIds[2] = pList[i] + 0x157;
        g_setupSelectedRouteIds[2] = pList[i];
        g_setupRouteTextIds[3] = pList[n - 1] + 0x157;
        g_setupSelectedRouteIds[3] = pList[n - 1];
    }
    FrontendNetwork_DrainMessageQueue();
}

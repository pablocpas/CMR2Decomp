#include "SavedGame.h"
#include "GameInfo.h"
#include "FloatToInt.h"
#include "Menu.h"
#include "Graphics.h"
#include "Input.h"
#include "Frontend.h"
#include "RegKey.h"
#include "InstallInfo.h"
#include "FileBuffer.h"
#include "GenericFileLoader.h"
#include "main.h"
#include "Font.h"
#include "FixedPoint.h"
#include "Game.h"
#include "Sound.h"
#include "RallyData.h"
#include "NetPlayers.h"
#include <stdio.h>
#include <stddef.h>
#include <string.h>
#include "LayoutChecks.h"
#include "../third_party/bink-sdk-1.0p/include/bink.h"
#include "OptionPreviewGeometry.h"
#include "CarImpact.h"
#include <io.h>
#include "Sprite.h"

BOOL Network_GetSessionStateFlag(void);

extern Menu g_menu0x00529918;

extern Menu g_menu0x00529af8;

extern Menu g_menu0x00529ed8;

extern Menu g_menu0x0052a0c0;

extern Menu g_menu0x0052a2a8;

extern Menu g_menu0x0052a490;

extern Menu g_menu0x0052a670;

extern Menu g_menu0x0052ad60;

void InRaceMenu_ResumeWithSound(Menu *pMenu, int param);

void InRaceMenu_RememberOptionCursor(Menu *pMenu, char enter);

void InRaceMenu_SkipBlankOptionRow(Menu *pMenu);

void InRaceMenu_BuildResumePage(void);

extern short g_backButtonMapping;

void InRaceMenu_DrawOptionList(Menu *pMenu);

// Rebuilds the main in-race menu. When param is non-zero it keeps the value of
// the item currently under the cursor and re-selects it. `value` is only set
// and used with a non-zero param, and `id` has no default (the switch covers
// every game mode), as in the original.
// FUNCTION: CMR2 0x00402c90
void InRaceMenu_RebuildMainPage(int param)
{
    int value;
    int index;
    short id;

    InRaceMenu_BuildResumePage();
    g_backButtonMapping = 0;
    if ((BYTE)param != 0)
        value = (int)g_menu0x0052ad60.items[g_menu0x0052ad60.cursor].value;
    Menu_Init(&g_menu0x0052ad60, 0, 0, 0, NULL, NULL, 1, 0, 1);
    if ((char)RallyDataState() == 1)
        Menu_AddItemType2(&g_menu0x0052ad60, 0, 9, &g_menu0x00529ed8, 0, 0);
    else
        Menu_AddItemType2(&g_menu0x0052ad60, 0, 9, &g_menu0x00529918, 0, 0);
    Menu_AddItemType2(&g_menu0x0052ad60, 0, 0xb, &g_menu0x0052a670, 0, 1);
    Menu_AddItemType2(&g_menu0x0052ad60, 0, 0xd, &g_menu0x0052a490, 0, 2);
    if (CGameInfo::GetGameModeOptionBit19() != 0) {
        if ((Network_GetSessionStateFlag() != 0 && CGameInfo::GetConfiguredGameMode() != 0xc) ||
            (Network_GetSessionStateFlag() == 0 && CGameInfo::GetConfiguredGameMode() == 0xa))
            Menu_AddItemType2(&g_menu0x0052ad60, 0, 0xf, &g_menu0x00529af8, 0, 3);
        if (Network_GetSessionStateFlag() != 0)
            Menu_AddItemType2(&g_menu0x0052ad60, 0, 0xf6, &g_menu0x0052a2a8, 0, 5);
    } else {
        Menu_AddItemType2(&g_menu0x0052ad60, 0, 0xf, &g_menu0x00529af8, 0, 3);
    }
    Menu_AddItemType2(&g_menu0x0052ad60, 0, 0x11, &g_menu0x0052a0c0, 0, 6);
    Menu_AddItemType4(&g_menu0x0052ad60, 0, 0x13, (MenuItemAction)InRaceMenu_ResumeWithSound, 7);
    Menu_SetCallbacks(&g_menu0x0052ad60, (MenuCallback)InRaceMenu_RememberOptionCursor, (MenuCallback)InRaceMenu_SkipBlankOptionRow,
                      (MenuCallback)InRaceMenu_DrawOptionList, NULL);
    if ((BYTE)param != 0)
        Menu_SelectItem(&g_menu0x0052ad60, value);
    else
        Menu_ValidateCursor(&g_menu0x0052ad60, 0);
    switch (CGameInfo::GetConfiguredGameMode()) {
    case 0:
    case 1:
    case 8:
        id = 0x25;
        break;
    case 2:
    case 3:
    case 9:
    case 10:
        id = 0x23;
        break;
    case 4:
        id = 0x27;
        break;
    case 5:
        id = 0x2b;
        break;
    case 6:
    case 7:
    case 0xb:
    case 0xc:
        id = 0x29;
        break;
    }
    index = Menu_FindItem(&g_menu0x0052ad60, 3);
    g_menu0x0052ad60.items[index].id = id;
    index = Menu_FindItem(&g_menu0x00529af8, 3);
    g_menu0x00529af8.items[index].id = id;
}

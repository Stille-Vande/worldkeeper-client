// Hosting bridge: bundled resource; an optional module copy uses this same script.
// Invoked on demand by the host broker. No event hooks, timers, or saved state.
// Self-contained. Never reads either the web or game password.

void main()
{
    if (!NWNXGetIsAvailable()) return;
    object m = GetModule();
    string id = GetLocalString(m, "NWHOST_REQUEST");
    string op = GetLocalString(m, "NWHOST_OPERATION");
    string arg = GetLocalString(m, "NWHOST_ARGUMENT");
    string key = GetLocalString(m, "NWHOST_KEY");
    DeleteLocalString(m, "NWHOST_REQUEST");
    DeleteLocalString(m, "NWHOST_OPERATION");
    DeleteLocalString(m, "NWHOST_ARGUMENT");
    DeleteLocalString(m, "NWHOST_KEY");
    if (GetStringLength(id) != 32) return;
    json result = JsonObject();
    if (op == "status")
    {
        result = JsonObjectSet(result, "module", JsonString(GetName(m)));
        json players = JsonArray();
        object pc = GetFirstPC();
        int n = 0;
        while (GetIsObjectValid(pc) && n < 128)
        {
            json p = JsonObject();
            p = JsonObjectSet(p, "id", JsonString(ObjectToString(pc)));
            p = JsonObjectSet(p, "name", JsonString(GetName(pc)));
            p = JsonObjectSet(p, "player", JsonString(GetPCPlayerName(pc)));
            p = JsonObjectSet(p, "key", JsonString(GetPCPublicCDKey(pc)));
            p = JsonObjectSet(p, "dm", JsonBool(GetIsDM(pc)));
            players = JsonArrayInsert(players, p);
            pc = GetNextPC(); n++;
        }
        result = JsonObjectSet(result, "players", players);
    }
    else if (op == "broadcast")
    {
        if (GetStringLength(arg) > 0 && GetStringLength(arg) <= 512)
        {
            object pc = GetFirstPC();
            while (GetIsObjectValid(pc)) { SendMessageToPC(pc, "[Server] " + arg); pc = GetNextPC(); }
            result = JsonObjectSet(result, "ok", JsonBool(TRUE));
        }
    }
    else if (op == "save")
    {
        ExportAllCharacters();
        result = JsonObjectSet(result, "ok", JsonBool(TRUE));
    }
    else if (op == "kick")
    {
        object pc = StringToObject(arg);
        if (GetIsObjectValid(pc) && (GetIsPC(pc) || GetIsDM(pc)) && GetStringLength(key) > 0 && GetPCPublicCDKey(pc) == key)
        {
            BootPC(pc);
            result = JsonObjectSet(result, "ok", JsonBool(TRUE));
        }
        else result = JsonObjectSet(result, "error", JsonString("That player is no longer connected"));
    }
    else result = JsonObjectSet(result, "error", JsonString("Unknown bridge operation"));
    PrintString("NWHOST:" + id + ":" + JsonDump(result));
}

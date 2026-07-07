//+------------------------------------------------------------------+
//|                                              SignalScalper.mq5    |
//|   Signal-following scalper for the Telegram MT5 Copier            |
//|                                                                   |
//|   The Python copier writes the active validated signal to         |
//|   C:\MT5Signals\signal.csv (direction,entry,sl,tp1,symbol,lot).   |
//|   This EA reads that file each tick and scalps in the signal's    |
//|   direction: takes quick fixed-USD profits, re-enters on adverse  |
//|   moves, and stops when the signal's TP1 (or SL) is reached.      |
//|                                                                   |
//|   SETUP REQUIREMENTS:                                             |
//|   1. Tools -> Options -> Expert Advisors -> "Allow DLL imports"   |
//|      MUST be enabled (the CSV lives outside the MQL5 sandbox,     |
//|      so it is read via kernel32).                                 |
//|   2. Attach to any chart; the EA trades the SIGNAL's symbol,      |
//|      not necessarily the chart symbol.                            |
//|   3. TEST ON DEMO FIRST. No strategy avoids all losses.           |
//+------------------------------------------------------------------+
#property copyright "TG-MT5 Copier"
#property version   "1.00"
#property strict

#include <Trade/Trade.mqh>

//--- kernel32 imports: read a file OUTSIDE the MQL5 file sandbox ----
#import "kernel32.dll"
long CreateFileW(string lpFileName, uint dwDesiredAccess, uint dwShareMode,
                 long lpSecurityAttributes, uint dwCreationDisposition,
                 uint dwFlagsAndAttributes, long hTemplateFile);
bool ReadFile(long hFile, uchar &lpBuffer[], uint nNumberOfBytesToRead,
              uint &lpNumberOfBytesRead[], long lpOverlapped);
bool CloseHandle(long hObject);
uint GetFileSize(long hFile, long lpFileSizeHigh);
#import

#define WIN_GENERIC_READ     0x80000000
#define WIN_FILE_SHARE_READ  0x00000001
#define WIN_FILE_SHARE_WRITE 0x00000002
#define WIN_OPEN_EXISTING    3

//--- Inputs -------------------------------------------------------------------
input group "=== Scalping ==="
input double  InpProfitTargetUSD  = 2.0;    // Close position when profit reaches this USD amount
input double  InpReEntryPips      = 10.0;   // Re-enter after price moves this many pips against us
input int     InpMaxPositions     = 3;      // Max simultaneous scalp positions

input group "=== Filters & risk ==="
input double  InpMaxSpreadPips    = 4.0;    // Skip entry if spread wider than this
input double  InpDailyLossLimit   = 50.0;   // Stop for the day after this USD drawdown (0=off)

input group "=== Misc ==="
input long    InpMagic            = 998899; // Magic number (different from MomentumScalper)
input int     InpSlippagePoints   = 20;     // Max deviation on order send
input string  InpSignalFile       = "C:\\MT5Signals\\signal.csv"; // Path to signal file

//--- Globals ------------------------------------------------------------------
CTrade   trade;

// Active signal
bool     g_scalping        = false;
string   g_direction       = "";
double   g_entry           = 0;
double   g_sl              = 0;
double   g_tp1             = 0;
string   g_symbol          = "";
double   g_lot             = 0.01;
double   g_pip             = 0;      // pip size for the SIGNAL's symbol
int      g_digits          = 5;
string   g_activeKey       = "";     // direction|symbol|tp1 of the running signal
double   g_lastEntryPrice  = 0;      // price of the most recent scalp entry

// Daily loss guard
double   g_dayStartEquity  = 0;
int      g_dayDay          = -1;
bool     g_haltedToday     = false;

//+------------------------------------------------------------------+
//| Simple stable hash of the signal key, persisted in a terminal    |
//| global variable so a restart never re-trades a finished signal.  |
//+------------------------------------------------------------------+
double KeyHash(const string key)
{
   long hash = 5381;
   int  len  = StringLen(key);
   for(int i = 0; i < len; i++)
      hash = ((hash << 5) + hash + StringGetCharacter(key, i)) & 0x7FFFFFFF;
   return (double)hash;
}

string ProcessedVarName() { return "SignalScalper_" + (string)InpMagic + "_done"; }

bool IsProcessed(const string key)
{
   if(!GlobalVariableCheck(ProcessedVarName())) return false;
   return GlobalVariableGet(ProcessedVarName()) == KeyHash(key);
}

void MarkProcessed(const string key)
{
   GlobalVariableSet(ProcessedVarName(), KeyHash(key));
}

//+------------------------------------------------------------------+
//| Read the signal file via kernel32 (path is outside the sandbox). |
//| Returns "" when the file is missing, empty or unreadable.        |
//+------------------------------------------------------------------+
string ReadSignalFile(const string path)
{
   long handle = CreateFileW(path, WIN_GENERIC_READ,
                             WIN_FILE_SHARE_READ | WIN_FILE_SHARE_WRITE,
                             0, WIN_OPEN_EXISTING, 0, 0);
   if(handle == -1 || handle == 0) return "";

   uint size = GetFileSize(handle, 0);
   if(size == 0 || size == 0xFFFFFFFF || size > 4096)
   {
      CloseHandle(handle);
      return "";
   }

   uchar buffer[];
   ArrayResize(buffer, (int)size);
   uint bytesRead[1];
   bytesRead[0] = 0;
   bool ok = ReadFile(handle, buffer, size, bytesRead, 0);
   CloseHandle(handle);
   if(!ok || bytesRead[0] == 0) return "";

   return CharArrayToString(buffer, 0, (int)bytesRead[0], CP_UTF8);
}

//+------------------------------------------------------------------+
//| Parse "direction,entry,sl,tp1,symbol,lot". Returns false if the  |
//| content is not a valid signal line.                              |
//+------------------------------------------------------------------+
bool ParseSignal(string content,
                 string &direction, double &entry, double &sl,
                 double &tp1, string &symbol, double &lot)
{
   StringReplace(content, "\r", "");
   string lines[];
   if(StringSplit(content, '\n', lines) < 1) return false;
   string line = lines[0];
   StringTrimLeft(line);
   StringTrimRight(line);
   if(StringLen(line) == 0) return false;

   string parts[];
   if(StringSplit(line, ',', parts) != 6) return false;
   for(int i = 0; i < 6; i++)
   {
      StringTrimLeft(parts[i]);
      StringTrimRight(parts[i]);
   }

   direction = parts[0];
   StringToUpper(direction);
   if(direction != "BUY" && direction != "SELL") return false;

   entry  = StringToDouble(parts[1]);
   sl     = StringToDouble(parts[2]);
   tp1    = StringToDouble(parts[3]);
   symbol = parts[4];
   lot    = StringToDouble(parts[5]);

   if(entry <= 0 || sl <= 0 || tp1 <= 0 || lot <= 0) return false;
   if(StringLen(symbol) < 3) return false;

   // Direction/level coherence: TP must sit on the profitable side.
   if(direction == "BUY"  && tp1 <= sl) return false;
   if(direction == "SELL" && tp1 >= sl) return false;

   return true;
}

//+------------------------------------------------------------------+
//| Pip size for an arbitrary symbol (3/5-digit broker aware).       |
//+------------------------------------------------------------------+
double PipFor(const string symbol, int &digitsOut)
{
   digitsOut = (int)SymbolInfoInteger(symbol, SYMBOL_DIGITS);
   double point = SymbolInfoDouble(symbol, SYMBOL_POINT);
   return (digitsOut == 3 || digitsOut == 5) ? point * 10.0 : point;
}

double SpreadPips()
{
   double ask = SymbolInfoDouble(g_symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(g_symbol, SYMBOL_BID);
   if(g_pip <= 0) return 0;
   return (ask - bid) / g_pip;
}

//+------------------------------------------------------------------+
//| Positions belonging to this EA on the signal symbol.             |
//+------------------------------------------------------------------+
int MyPositions()
{
   int count = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      if(PositionGetTicket(i) == 0) continue;
      if(PositionGetString(POSITION_SYMBOL) == g_symbol &&
         PositionGetInteger(POSITION_MAGIC) == InpMagic)
         count++;
   }
   return count;
}

void CloseAllMyPositions(const string reason)
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if(PositionGetString(POSITION_SYMBOL) != g_symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      if(trade.PositionClose(ticket))
         PrintFormat("SignalScalper: closed #%I64u (%s)", ticket, reason);
      else
         PrintFormat("SignalScalper: FAILED to close #%I64u (%s): %s",
                     ticket, reason, trade.ResultComment());
   }
}

//+------------------------------------------------------------------+
//| Open one scalp position in the signal direction.                 |
//| Broker-side SL/TP are attached as a crash-safety net (the EA     |
//| normally exits earlier on the USD target / TP1 / SL logic).      |
//+------------------------------------------------------------------+
bool OpenScalp()
{
   if(SpreadPips() > InpMaxSpreadPips)
   {
      PrintFormat("SignalScalper: entry skipped, spread %.1f > %.1f pips",
                  SpreadPips(), InpMaxSpreadPips);
      return false;
   }

   double sl = NormalizeDouble(g_sl, g_digits);
   double tp = NormalizeDouble(g_tp1, g_digits);
   bool ok;
   double fill;

   if(g_direction == "BUY")
   {
      fill = SymbolInfoDouble(g_symbol, SYMBOL_ASK);
      ok = trade.Buy(g_lot, g_symbol, 0.0, sl, tp, "SignalScalper");
   }
   else
   {
      fill = SymbolInfoDouble(g_symbol, SYMBOL_BID);
      ok = trade.Sell(g_lot, g_symbol, 0.0, sl, tp, "SignalScalper");
   }

   if(ok)
   {
      g_lastEntryPrice = fill;
      PrintFormat("SignalScalper: %s %.2f %s @ %s (SL %s TP1 %s)",
                  g_direction, g_lot, g_symbol,
                  DoubleToString(fill, g_digits),
                  DoubleToString(sl, g_digits),
                  DoubleToString(tp, g_digits));
   }
   else
      PrintFormat("SignalScalper: order FAILED: %s", trade.ResultComment());

   return ok;
}

//+------------------------------------------------------------------+
//| Adopt a new signal and start scalping mode.                      |
//+------------------------------------------------------------------+
void StartSignal(const string direction, double entry, double sl,
                 double tp1, const string symbol, double lot,
                 const string key)
{
   // A superseding signal makes the previous scalp context stale.
   if(g_scalping && MyPositions() > 0)
      CloseAllMyPositions("superseded by new signal");

   g_direction      = direction;
   g_entry          = entry;
   g_sl             = sl;
   g_tp1            = tp1;
   g_symbol         = symbol;
   g_lot            = lot;
   g_activeKey      = key;
   g_lastEntryPrice = 0;
   g_scalping       = true;

   SymbolSelect(g_symbol, true);
   g_pip = PipFor(g_symbol, g_digits);
   trade.SetTypeFillingBySymbol(g_symbol);

   PrintFormat("SignalScalper: NEW SIGNAL %s %s entry=%s sl=%s tp1=%s lot=%.2f",
               g_direction, g_symbol,
               DoubleToString(g_entry, g_digits),
               DoubleToString(g_sl, g_digits),
               DoubleToString(g_tp1, g_digits), g_lot);
}

//+------------------------------------------------------------------+
//| Finish the current signal: close everything, remember the key so |
//| the same file content is ignored until a new signal arrives.     |
//+------------------------------------------------------------------+
void FinishSignal(const string reason)
{
   CloseAllMyPositions(reason);
   MarkProcessed(g_activeKey);
   PrintFormat("SignalScalper: signal finished (%s) — waiting for a new one", reason);
   g_scalping       = false;
   g_lastEntryPrice = 0;
}

//+------------------------------------------------------------------+
int OnInit()
{
   trade.SetExpertMagicNumber(InpMagic);
   trade.SetDeviationInPoints(InpSlippagePoints);

   if(!TerminalInfoInteger(TERMINAL_DLLS_ALLOWED))
   {
      Print("SignalScalper ERROR: 'Allow DLL imports' is DISABLED. ",
            "Enable it in Tools -> Options -> Expert Advisors, ",
            "otherwise the signal file cannot be read.");
      return(INIT_FAILED);
   }

   // Resume after a restart: if we still hold positions, re-adopt the
   // current file content as the active signal so exits keep working.
   string content = ReadSignalFile(InpSignalFile);
   if(content != "")
   {
      string direction, symbol; double entry, sl, tp1, lot;
      if(ParseSignal(content, direction, entry, sl, tp1, symbol, lot))
      {
         string key = direction + "|" + symbol + "|" + DoubleToString(tp1, 5);
         if(!IsProcessed(key))
         {
            // Only auto-resume when positions already exist; otherwise wait
            // for OnTick to treat it as a fresh signal.
            g_symbol = symbol;
            g_pip    = PipFor(symbol, g_digits);
            for(int i = PositionsTotal() - 1; i >= 0; i--)
            {
               if(PositionGetTicket(i) == 0) continue;
               if(PositionGetString(POSITION_SYMBOL) == symbol &&
                  PositionGetInteger(POSITION_MAGIC) == InpMagic)
               {
                  StartSignal(direction, entry, sl, tp1, symbol, lot, key);
                  g_lastEntryPrice = PositionGetDouble(POSITION_PRICE_OPEN);
                  Print("SignalScalper: resumed active signal after restart");
                  break;
               }
            }
         }
      }
   }

   PrintFormat("SignalScalper v1.00 | file=%s | target=$%.2f | re-entry=%.1f pips | max pos=%d",
               InpSignalFile, InpProfitTargetUSD, InpReEntryPips, InpMaxPositions);
   return(INIT_SUCCEEDED);
}

//+------------------------------------------------------------------+
void OnTick()
{
   //--- Daily loss guard bookkeeping -----------------------------------------
   MqlDateTime now;
   TimeToStruct(TimeCurrent(), now);
   if(now.day != g_dayDay)
   {
      g_dayDay          = now.day;
      g_dayStartEquity  = AccountInfoDouble(ACCOUNT_EQUITY);
      g_haltedToday     = false;
   }
   if(InpDailyLossLimit > 0 && !g_haltedToday)
   {
      double drawdown = g_dayStartEquity - AccountInfoDouble(ACCOUNT_EQUITY);
      if(drawdown >= InpDailyLossLimit)
      {
         g_haltedToday = true;
         PrintFormat("SignalScalper: daily loss limit hit (%.2f USD) — no new entries today",
                     drawdown);
      }
   }

   //--- Detect a new signal ---------------------------------------------------
   string content = ReadSignalFile(InpSignalFile);
   if(content != "")
   {
      string direction, symbol; double entry, sl, tp1, lot;
      if(ParseSignal(content, direction, entry, sl, tp1, symbol, lot))
      {
         string key = direction + "|" + symbol + "|" + DoubleToString(tp1, 5);
         if(key != g_activeKey && !IsProcessed(key))
            StartSignal(direction, entry, sl, tp1, symbol, lot, key);
      }
   }

   if(!g_scalping) return;

   MqlTick tick;
   if(!SymbolInfoTick(g_symbol, tick)) return;
   double bid = tick.bid;
   double ask = tick.ask;
   if(bid <= 0 || ask <= 0) return;

   //--- Stop conditions: TP1 reached / SL hit --------------------------------
   if(g_direction == "BUY")
   {
      if(bid >= g_tp1) { FinishSignal("TP1 reached"); return; }
      if(bid <= g_sl)  { FinishSignal("SL hit");      return; }
   }
   else
   {
      if(ask <= g_tp1) { FinishSignal("TP1 reached"); return; }
      if(ask >= g_sl)  { FinishSignal("SL hit");      return; }
   }

   //--- Per-position USD profit target ----------------------------------------
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if(PositionGetString(POSITION_SYMBOL) != g_symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      if(PositionGetDouble(POSITION_PROFIT) >= InpProfitTargetUSD)
      {
         if(trade.PositionClose(ticket))
            PrintFormat("SignalScalper: profit target $%.2f banked on #%I64u",
                        InpProfitTargetUSD, ticket);
      }
   }

   //--- Entries ----------------------------------------------------------------
   if(g_haltedToday) return;

   int open = MyPositions();
   if(open == 0)
   {
      // First entry of the signal — or re-arm after the USD target closed
      // everything while TP1 is still ahead: keep scalping until TP1/SL.
      OpenScalp();
      return;
   }

   if(open < InpMaxPositions && g_lastEntryPrice > 0)
   {
      double adverse;
      if(g_direction == "BUY")
         adverse = g_lastEntryPrice - ask;   // price fell below our last buy
      else
         adverse = bid - g_lastEntryPrice;   // price rose above our last sell
      if(adverse >= InpReEntryPips * g_pip)
         OpenScalp();
   }
}
//+------------------------------------------------------------------+

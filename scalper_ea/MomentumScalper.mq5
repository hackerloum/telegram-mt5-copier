//+------------------------------------------------------------------+
//|                                            MomentumScalper.mq5    |
//|   Momentum / range-breakout scalper for MetaTrader 5             |
//|                                                                  |
//|   Enters on a real move (range breakout + momentum), takes quick |
//|   pips, trails the stop. v1.1 adds loss-reduction tools:         |
//|   break-even, higher-TF trend filter, consec-loss halt, cooldown.|
//|                                                                  |
//|   NOTE: no strategy avoids ALL losses. These features keep       |
//|   losses small and controlled — that is what actually works.     |
//|   TEST IN THE STRATEGY TESTER ON DEMO BEFORE LIVE.               |
//+------------------------------------------------------------------+
#property copyright "TG-MT5 Copier"
#property version   "1.10"
#property strict

#include <Trade/Trade.mqh>

//--- Inputs -------------------------------------------------------------------
input group "=== Strategy ==="
input int     InpLookbackBars      = 20;     // Range lookback (bars) for breakout level
input int     InpMomentumBars      = 3;      // Bars to measure momentum over
input double  InpMinMomentumPips    = 8.0;   // Min move (pips) to confirm a real breakout
input bool    InpTradeBothWays     = true;   // Allow both BUY and SELL

input group "=== Trade sizing & exits (in pips) ==="
input double  InpLot               = 0.1;    // Fixed lot size
input double  InpStopLossPips      = 12.0;   // Stop loss (pips)
input double  InpTakeProfitPips    = 18.0;   // Take profit (pips)
input double  InpTrailStartPips    = 8.0;    // Start trailing after this profit (pips)
input double  InpTrailDistPips     = 6.0;    // Trailing distance (pips)

input group "=== Loss reduction ==="
input double  InpBreakevenPips     = 6.0;    // Move SL to entry after this profit (0 = off)
input double  InpBreakevenLockPips = 1.0;    // Lock this many pips when going break-even
input bool    InpUseTrendFilter    = true;   // Only trade with the higher-timeframe trend
input ENUM_TIMEFRAMES InpTrendTF   = PERIOD_H1;   // Higher timeframe for trend
input int     InpTrendEMA          = 50;     // Trend EMA period on that timeframe
input int     InpMaxConsecLosses   = 3;      // Halt for the day after N losses in a row (0 = off)
input int     InpCooldownBars      = 3;      // Bars to wait after a loss before re-entering

input group "=== Filters ==="
input double  InpMaxSpreadPips     = 4.0;    // Skip entries if spread wider than this (pips)
input int     InpMaxPositions      = 1;      // Max concurrent positions (this EA)
input bool    InpOneEntryPerBar    = true;   // At most one entry per bar
input bool    InpUseHours          = false;  // Restrict trading hours (server time)
input int     InpStartHour         = 7;      // Trading start hour
input int     InpEndHour           = 20;     // Trading end hour

input group "=== Risk guard ==="
input double  InpDailyLossLimit    = 50.0;   // Stop for the day after this loss (0 = off)

input group "=== Misc ==="
input long    InpMagic             = 778877; // Magic number
input int     InpSlippagePoints    = 20;     // Max deviation (points)

//--- Globals ------------------------------------------------------------------
CTrade   trade;
double   g_pip;
datetime g_lastEntryBar = 0;
double   g_dayStartEquity = 0;
int      g_dayDay = -1;
int      g_consecLosses = 0;
bool     g_haltedToday = false;
datetime g_cooldownUntil = 0;
int      g_trendHandle = INVALID_HANDLE;

//+------------------------------------------------------------------+
int OnInit()
{
   int digits = (int)SymbolInfoInteger(_Symbol, SYMBOL_DIGITS);
   double point = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   g_pip = (digits == 3 || digits == 5) ? point * 10.0 : point;

   trade.SetExpertMagicNumber(InpMagic);
   trade.SetDeviationInPoints(InpSlippagePoints);
   trade.SetTypeFillingBySymbol(_Symbol);

   if(InpUseTrendFilter)
   {
      g_trendHandle = iMA(_Symbol, InpTrendTF, InpTrendEMA, 0, MODE_EMA, PRICE_CLOSE);
      if(g_trendHandle == INVALID_HANDLE)
         Print("WARNING: could not create trend EMA handle — trend filter disabled");
   }

   PrintFormat("MomentumScalper v1.1 | %s | pip=%.5f | lot=%.2f", _Symbol, g_pip, InpLot);
   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason)
{
   if(g_trendHandle != INVALID_HANDLE) IndicatorRelease(g_trendHandle);
}

//+------------------------------------------------------------------+
double Pips(double pips) { return pips * g_pip; }

double Spread()
{
   return SymbolInfoDouble(_Symbol, SYMBOL_ASK) - SymbolInfoDouble(_Symbol, SYMBOL_BID);
}

int MyPositions()
{
   int count = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      if(PositionGetTicket(i) == 0) continue;
      if(PositionGetString(POSITION_SYMBOL) == _Symbol &&
         PositionGetInteger(POSITION_MAGIC) == InpMagic)
         count++;
   }
   return count;
}

bool WithinHours()
{
   if(!InpUseHours) return true;
   MqlDateTime t; TimeToStruct(TimeCurrent(), t);
   if(InpStartHour <= InpEndHour) return (t.hour >= InpStartHour && t.hour < InpEndHour);
   return (t.hour >= InpStartHour || t.hour < InpEndHour);
}

//--- reset daily counters when the day changes -------------------------------
void CheckNewDay()
{
   MqlDateTime t; TimeToStruct(TimeCurrent(), t);
   if(t.day != g_dayDay)
   {
      g_dayDay = t.day;
      g_dayStartEquity = AccountInfoDouble(ACCOUNT_EQUITY);
      g_consecLosses = 0;
      g_haltedToday = false;
      g_cooldownUntil = 0;
   }
}

bool DailyLossHit()
{
   if(InpDailyLossLimit <= 0) return false;
   double dd = g_dayStartEquity - AccountInfoDouble(ACCOUNT_EQUITY);
   return (dd >= InpDailyLossLimit);
}

//--- higher-timeframe trend: +1 up, -1 down, 0 unknown -----------------------
int TrendDir()
{
   if(!InpUseTrendFilter || g_trendHandle == INVALID_HANDLE) return 0;
   double buf[];
   if(CopyBuffer(g_trendHandle, 0, 0, 2, buf) < 2) return 0;
   double ema = buf[1];  // last closed value
   double price = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   if(price > ema) return 1;
   if(price < ema) return -1;
   return 0;
}

//+------------------------------------------------------------------+
//| Track closed trades: count consecutive losses, start cooldown    |
//+------------------------------------------------------------------+
void OnTradeTransaction(const MqlTradeTransaction& trans,
                        const MqlTradeRequest& request,
                        const MqlTradeResult& result)
{
   if(trans.type != TRADE_TRANSACTION_DEAL_ADD) return;
   ulong deal = trans.deal;
   if(!HistoryDealSelect(deal)) return;
   if(HistoryDealGetString(deal, DEAL_SYMBOL) != _Symbol) return;
   if(HistoryDealGetInteger(deal, DEAL_MAGIC) != InpMagic) return;
   if(HistoryDealGetInteger(deal, DEAL_ENTRY) != DEAL_ENTRY_OUT) return;

   double profit = HistoryDealGetDouble(deal, DEAL_PROFIT)
                 + HistoryDealGetDouble(deal, DEAL_SWAP)
                 + HistoryDealGetDouble(deal, DEAL_COMMISSION);
   if(profit < 0)
   {
      g_consecLosses++;
      g_cooldownUntil = TimeCurrent() + InpCooldownBars * PeriodSeconds(_Period);
      if(InpMaxConsecLosses > 0 && g_consecLosses >= InpMaxConsecLosses)
      {
         g_haltedToday = true;
         PrintFormat("Halted for the day: %d consecutive losses", g_consecLosses);
      }
   }
   else if(profit > 0)
   {
      g_consecLosses = 0;
   }
}

//+------------------------------------------------------------------+
//| Manage open trades: break-even, then trailing                    |
//+------------------------------------------------------------------+
void ManageOpenTrades()
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;

      long   type = PositionGetInteger(POSITION_TYPE);
      double open = PositionGetDouble(POSITION_PRICE_OPEN);
      double sl   = PositionGetDouble(POSITION_SL);
      double tp   = PositionGetDouble(POSITION_TP);
      double bid  = SymbolInfoDouble(_Symbol, SYMBOL_BID);
      double ask  = SymbolInfoDouble(_Symbol, SYMBOL_ASK);

      if(type == POSITION_TYPE_BUY)
      {
         double profit = bid - open;
         double newSL = sl;
         // break-even
         if(InpBreakevenPips > 0 && profit >= Pips(InpBreakevenPips))
         {
            double be = NormalizeDouble(open + Pips(InpBreakevenLockPips), _Digits);
            if(be > newSL) newSL = be;
         }
         // trailing
         if(profit >= Pips(InpTrailStartPips))
         {
            double tr = NormalizeDouble(bid - Pips(InpTrailDistPips), _Digits);
            if(tr > newSL) newSL = tr;
         }
         if(newSL > sl) trade.PositionModify(ticket, newSL, tp);
      }
      else if(type == POSITION_TYPE_SELL)
      {
         double profit = open - ask;
         double newSL = sl;
         if(InpBreakevenPips > 0 && profit >= Pips(InpBreakevenPips))
         {
            double be = NormalizeDouble(open - Pips(InpBreakevenLockPips), _Digits);
            if(sl == 0 || be < newSL) newSL = be;
         }
         if(profit >= Pips(InpTrailStartPips))
         {
            double tr = NormalizeDouble(ask + Pips(InpTrailDistPips), _Digits);
            if(sl == 0 || tr < newSL) newSL = tr;
         }
         if(newSL != sl && (sl == 0 || newSL < sl)) trade.PositionModify(ticket, newSL, tp);
      }
   }
}

//+------------------------------------------------------------------+
void OnTick()
{
   CheckNewDay();
   ManageOpenTrades();

   // --- entry gates ---
   if(g_haltedToday) return;
   if(DailyLossHit()) return;
   if(TimeCurrent() < g_cooldownUntil) return;
   if(!WithinHours()) return;
   if(MyPositions() >= InpMaxPositions) return;
   if(Spread() > Pips(InpMaxSpreadPips)) return;

   datetime barTime = (datetime)iTime(_Symbol, _Period, 0);
   if(InpOneEntryPerBar && barTime == g_lastEntryBar) return;

   // --- breakout level over last N closed bars ---
   int hh = iHighest(_Symbol, _Period, MODE_HIGH, InpLookbackBars, 1);
   int ll = iLowest(_Symbol, _Period, MODE_LOW, InpLookbackBars, 1);
   if(hh < 0 || ll < 0) return;
   double rangeHigh = iHigh(_Symbol, _Period, hh);
   double rangeLow  = iLow(_Symbol, _Period, ll);

   // --- momentum ---
   double momentum = iClose(_Symbol, _Period, 0) - iClose(_Symbol, _Period, InpMomentumBars);
   double minMove = Pips(InpMinMomentumPips);

   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   int trend = TrendDir();

   // BUY: breakout up + momentum + (trend up or filter off)
   if(ask > rangeHigh && momentum >= minMove && (!InpUseTrendFilter || trend >= 0))
   {
      double sl = NormalizeDouble(ask - Pips(InpStopLossPips), _Digits);
      double tp = NormalizeDouble(ask + Pips(InpTakeProfitPips), _Digits);
      if(trade.Buy(InpLot, _Symbol, ask, sl, tp, "MomentumScalper"))
      {
         g_lastEntryBar = barTime;
         PrintFormat("BUY break %.5f mom=%.5f trend=%d", rangeHigh, momentum, trend);
      }
      return;
   }

   // SELL: breakout down + momentum + (trend down or filter off)
   if(InpTradeBothWays && bid < rangeLow && momentum <= -minMove && (!InpUseTrendFilter || trend <= 0))
   {
      double sl = NormalizeDouble(bid + Pips(InpStopLossPips), _Digits);
      double tp = NormalizeDouble(bid - Pips(InpTakeProfitPips), _Digits);
      if(trade.Sell(InpLot, _Symbol, bid, sl, tp, "MomentumScalper"))
      {
         g_lastEntryBar = barTime;
         PrintFormat("SELL break %.5f mom=%.5f trend=%d", rangeLow, momentum, trend);
      }
      return;
   }
}
//+------------------------------------------------------------------+

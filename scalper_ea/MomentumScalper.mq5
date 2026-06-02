//+------------------------------------------------------------------+
//|                                            MomentumScalper.mq5    |
//|   Momentum / range-breakout scalper for MetaTrader 5             |
//|                                                                  |
//|   Idea: when price breaks a recent high/low WITH momentum,       |
//|   enter in the direction of the move, take quick pips, and       |
//|   trail the stop to ride the move while locking profit.          |
//|                                                                  |
//|   Attach to a chart (e.g. XAUUSD M1/M5). Enable AutoTrading.     |
//|   TEST IN THE STRATEGY TESTER ON A DEMO ACCOUNT FIRST.           |
//+------------------------------------------------------------------+
#property copyright "TG-MT5 Copier"
#property version   "1.00"
#property strict

#include <Trade/Trade.mqh>

//--- Inputs -------------------------------------------------------------------
input group "=== Strategy ==="
input int     InpLookbackBars      = 20;     // Range lookback (bars) for breakout level
input int     InpMomentumBars      = 3;      // Bars to measure momentum over
input double  InpMinMomentumPips    = 8.0;   // Min move (pips) over momentum bars to confirm
input bool    InpTradeBothWays     = true;   // Allow both BUY and SELL

input group "=== Trade sizing & exits (in pips) ==="
input double  InpLot               = 0.01;   // Fixed lot size
input double  InpStopLossPips      = 12.0;   // Stop loss (pips)
input double  InpTakeProfitPips    = 18.0;   // Take profit (pips)
input double  InpTrailStartPips    = 8.0;    // Start trailing after this much profit (pips)
input double  InpTrailDistPips     = 6.0;    // Trailing distance (pips)

input group "=== Filters ==="
input double  InpMaxSpreadPips     = 4.0;    // Skip entries if spread wider than this (pips)
input int     InpMaxPositions      = 1;      // Max concurrent positions (this EA)
input bool    InpOneEntryPerBar    = true;   // At most one entry per bar
input bool    InpUseHours          = false;  // Restrict trading hours (server time)
input int     InpStartHour         = 7;      // Trading start hour
input int     InpEndHour           = 20;     // Trading end hour

input group "=== Risk guard ==="
input double  InpDailyLossLimit    = 50.0;   // Stop for the day after this loss (account ccy, 0 = off)

input group "=== Misc ==="
input long    InpMagic             = 778877; // Magic number (identifies this EA's trades)
input int     InpSlippagePoints    = 20;     // Max deviation (points)

//--- Globals ------------------------------------------------------------------
CTrade   trade;
double   g_pip;            // size of one "pip" in price
datetime g_lastBarTime = 0;
datetime g_lastEntryBar = 0;
double   g_dayStartEquity = 0;
int      g_dayStartDay = -1;

//+------------------------------------------------------------------+
int OnInit()
{
   // Pip = 10 points on 3/5-digit symbols, else 1 point (standard convention)
   int digits = (int)SymbolInfoInteger(_Symbol, SYMBOL_DIGITS);
   double point = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   g_pip = (digits == 3 || digits == 5) ? point * 10.0 : point;

   trade.SetExpertMagicNumber(InpMagic);
   trade.SetDeviationInPoints(InpSlippagePoints);
   trade.SetTypeFillingBySymbol(_Symbol);

   PrintFormat("MomentumScalper started | %s | pip=%.5f | lot=%.2f", _Symbol, g_pip, InpLot);
   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason) {}

//+------------------------------------------------------------------+
double Pips(double pips) { return pips * g_pip; }

double Spread()
{
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   return ask - bid;
}

int MyPositions()
{
   int count = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if(PositionGetString(POSITION_SYMBOL) == _Symbol &&
         PositionGetInteger(POSITION_MAGIC) == InpMagic)
         count++;
   }
   return count;
}

bool WithinHours()
{
   if(!InpUseHours) return true;
   MqlDateTime t;
   TimeToStruct(TimeCurrent(), t);
   if(InpStartHour <= InpEndHour)
      return (t.hour >= InpStartHour && t.hour < InpEndHour);
   return (t.hour >= InpStartHour || t.hour < InpEndHour);
}

bool DailyLossHit()
{
   if(InpDailyLossLimit <= 0) return false;
   MqlDateTime t;
   TimeToStruct(TimeCurrent(), t);
   if(t.day != g_dayStartDay)
   {
      g_dayStartDay = t.day;
      g_dayStartEquity = AccountInfoDouble(ACCOUNT_EQUITY);
   }
   double dd = g_dayStartEquity - AccountInfoDouble(ACCOUNT_EQUITY);
   return (dd >= InpDailyLossLimit);
}

//+------------------------------------------------------------------+
//| Trailing stop management                                         |
//+------------------------------------------------------------------+
void ManageTrailing()
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;

      long type = PositionGetInteger(POSITION_TYPE);
      double open = PositionGetDouble(POSITION_PRICE_OPEN);
      double sl   = PositionGetDouble(POSITION_SL);
      double tp   = PositionGetDouble(POSITION_TP);
      double bid  = SymbolInfoDouble(_Symbol, SYMBOL_BID);
      double ask  = SymbolInfoDouble(_Symbol, SYMBOL_ASK);

      if(type == POSITION_TYPE_BUY)
      {
         double profit = bid - open;
         if(profit >= Pips(InpTrailStartPips))
         {
            double newSL = NormalizeDouble(bid - Pips(InpTrailDistPips), _Digits);
            if(newSL > sl)
               trade.PositionModify(ticket, newSL, tp);
         }
      }
      else if(type == POSITION_TYPE_SELL)
      {
         double profit = open - ask;
         if(profit >= Pips(InpTrailStartPips))
         {
            double newSL = NormalizeDouble(ask + Pips(InpTrailDistPips), _Digits);
            if(sl == 0 || newSL < sl)
               trade.PositionModify(ticket, newSL, tp);
         }
      }
   }
}

//+------------------------------------------------------------------+
//| Main entry logic                                                 |
//+------------------------------------------------------------------+
void OnTick()
{
   // Always manage open trades
   ManageTrailing();

   // --- entry gates ---
   if(DailyLossHit()) return;
   if(!WithinHours()) return;
   if(MyPositions() >= InpMaxPositions) return;
   if(Spread() > Pips(InpMaxSpreadPips)) return;

   // one entry per bar
   datetime barTime = (datetime)iTime(_Symbol, _Period, 0);
   if(InpOneEntryPerBar && barTime == g_lastEntryBar) return;

   // --- breakout level over the last N closed bars (shift 1..Lookback) ---
   int hh = iHighest(_Symbol, _Period, MODE_HIGH, InpLookbackBars, 1);
   int ll = iLowest(_Symbol, _Period, MODE_LOW, InpLookbackBars, 1);
   if(hh < 0 || ll < 0) return;
   double rangeHigh = iHigh(_Symbol, _Period, hh);
   double rangeLow  = iLow(_Symbol, _Period, ll);

   // --- momentum: close now vs close N bars ago, in price ---
   double closeNow = iClose(_Symbol, _Period, 0);
   double closePast = iClose(_Symbol, _Period, InpMomentumBars);
   double momentum = closeNow - closePast;
   double minMove = Pips(InpMinMomentumPips);

   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);

   // BUY: price breaks above recent range with upward momentum
   if(ask > rangeHigh && momentum >= minMove)
   {
      double sl = NormalizeDouble(ask - Pips(InpStopLossPips), _Digits);
      double tp = NormalizeDouble(ask + Pips(InpTakeProfitPips), _Digits);
      if(trade.Buy(InpLot, _Symbol, ask, sl, tp, "MomentumScalper"))
      {
         g_lastEntryBar = barTime;
         PrintFormat("BUY break %.5f mom=%.5f sl=%.5f tp=%.5f", rangeHigh, momentum, sl, tp);
      }
      return;
   }

   // SELL: price breaks below recent range with downward momentum
   if(InpTradeBothWays && bid < rangeLow && momentum <= -minMove)
   {
      double sl = NormalizeDouble(bid + Pips(InpStopLossPips), _Digits);
      double tp = NormalizeDouble(bid - Pips(InpTakeProfitPips), _Digits);
      if(trade.Sell(InpLot, _Symbol, bid, sl, tp, "MomentumScalper"))
      {
         g_lastEntryBar = barTime;
         PrintFormat("SELL break %.5f mom=%.5f sl=%.5f tp=%.5f", rangeLow, momentum, sl, tp);
      }
      return;
   }
}
//+------------------------------------------------------------------+

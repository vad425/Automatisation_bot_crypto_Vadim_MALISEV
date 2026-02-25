from binance.client import Client
import binance
import time
from datetime import datetime
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from binance.enums import *
from binance.exceptions import BinanceAPIException
from decimal import Decimal, ROUND_DOWN
import math

pair = "SOLUSDC"

API_IDENTIFIANT = "prive"
API_CODE = "prive"

client = Client(API_IDENTIFIANT, API_CODE)

def formater(n, precision):
    return str(Decimal(n).quantize(Decimal("0.001"), rounding=ROUND_DOWN))

def formater_sans_str(n, precision):
    return (Decimal(n).quantize(Decimal("0.001"), rounding=ROUND_DOWN))

def ordre_limite (paire,quantite,prix):  #creer un ordre d'achat
    quantite_en_valeur = quantite / prix
    info = client.get_symbol_info(paire)
    
    for f in info['filters']:
        if f['filterType'] == 'LOT_SIZE': 
            step_size = f['stepSize']  #pour savoir le nombre de virgule autoriser apres les 0.001 pour ca 
        if f['filterType'] == 'PRICE_FILTER':
            tick_size = f['tickSize'] #0.01 taille odre achat
            

    
    quantite_formatee = round(quantite_en_valeur, 3)
    prix_formate = round(prix, 2)
    
    order = client.create_order( #creation ordre limite achat
        symbol=paire,
        side=SIDE_BUY,
        type=ORDER_TYPE_LIMIT,
        timeInForce=TIME_IN_FORCE_GTC,
        quantity=quantite_formatee,
        price= str(prix_formate)
    )
    
    order_id = order['orderId']
    return order, order_id, quantite_formatee

#exemple d'odre
#ordre_limite("SOLUSDC", 30, 139 )

def order_oco (tp, stop, paire, quantite_actif): #creer un ordre oco pour le take profit et le stop loss
    
    quantite_formatee = round(quantite_actif, 3)
    tp = round(tp, 2)
    stop = round(stop, 2)
    
    order = client.create_oco_order(
        symbol=paire,
        side=SIDE_SELL,
        quantity=quantite_formatee,
        price=str(tp),              # prix limite normal
        stopPrice=str(stop*1.003),          # déclencheur du stop-limit
        stopLimitPrice=str(stop),     # prix de vente réel après déclenchement
        stopLimitTimeInForce=TIME_IN_FORCE_GTC
    )
    

    return order

def ordre_sell (stop, quantite, paire): #creer un ordre limite de vente pour le stop loss
    
    quantite_formatee = round(quantite, 3)
    stop = round(stop, 2)
    
    order = client.create_order(
    symbol=paire,
    side=Client.SIDE_SELL,
    type=Client.ORDER_TYPE_LIMIT,
    timeInForce=Client.TIME_IN_FORCE_GTC,  # GTC = Good Till Canceled
    quantity=quantite_formatee,
    price=str(stop)  # Binance attend une string ici
    )
    
    return order



list_faire_value_gap_deja_vsisite = set()#{159,141}

order_id = ""

while True: #Boucle infinie pour que le bot tourne en continu
    print(datetime.utcnow())

    #importation des donné
    debut = "2025-06-27"#"2025-06-10"
    fin = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    interval = Client.KLINE_INTERVAL_1HOUR

    data = client.get_historical_klines(pair, interval, debut, fin)

    #les mettres dans un dataframe
    df = pd.DataFrame(data, columns=[
        "jour", "open", "high", "low", "close", "volume",
        "close_time", "quote_asset_volume", "number_of_trades",
        "taker_buy_base_volume", "taker_buy_quote_volume", "ignore"
    ])

    val_colonne = [
        "open", "high", "low", "close", "volume", "quote_asset_volume", "number_of_trades",
        "taker_buy_base_volume", "taker_buy_quote_volume", "ignore"
    ]

    for col in val_colonne:
        df[col] = df[col].astype(float)
        
    df['jour'] = pd.to_datetime(df['jour'], unit='ms')
    df["close_time"] = pd.to_datetime(df["close_time"], unit='ms')

    print(df)
    
    

        
    #detection des fair value gap

    def sens_bougie (ouvert, fermet):
        if (ouvert > fermet):
            return 0 #bougie rouge
        else:
            return 1 #bougie verte
        
    #creation de la moyenne mobile
    def ma (cloture, interval): 
        res = cloture.rolling(window=interval).mean()
        return res

    #fibonnaci pour avoir le prix d'entré
    def fibonacci_50(max, min): 
        retracement  = max - min
        return max - 0.5 * retracement

    ma_81 = ma(df["close"], 81)
    print(ma_81)

    def detection_tous_vfg (haut, bas, ouverture, fermeture, ma):
        cpt = 0
        liste_date = []
        liste_sens_bougie = []
        tmp = 0
        for i in range (len(haut)-2):
            if (fermeture[i]> ma[i]):
                direction = sens_bougie(ouverture[i], fermeture[i])
                if (direction == 1) and (sens_bougie(ouverture[i+1], fermeture[i+1]) == 1) and ((sens_bougie(ouverture[i+2], fermeture[i+2]) == 1) or (sens_bougie(ouverture[i+2], fermeture[i+2]) == 0)):
                    if (haut[i] < bas[i+2]): 
                        cpt += 1
                        liste_date.append(i+1)
                        liste_sens_bougie.append(sens_bougie(ouverture[i+1], fermeture[i+1]))
                if (direction == 0) and (sens_bougie(ouverture[i+1], fermeture[i+1]) == 1) and (sens_bougie(ouverture[i+2], fermeture[i+2]) == 1) :
                    if (haut[i] < bas[i+2]): 
                        cpt += 1
                        liste_date.append(i+1)
                        liste_sens_bougie.append(sens_bougie(ouverture[i+1], fermeture[i+1]))
        return cpt, liste_date, liste_sens_bougie
    

    nb, liste_res, liste_bougie_res = detection_tous_vfg (df["high"], df["low"], df["open"], df["close"], ma_81, list_faire_value_gap_deja_vsisite)
    # print("liste res",liste_res)
    les_date = [df["jour"][i] for i in liste_res]
    # print("les dates", les_date)

    list_entre = [float(fibonacci_50(df["low"][i+1], df["high"][i-1])) for i  in liste_res ]
    list_stop = [float(df["low"][i-1]) for i in liste_res]
    # print(list_entre)
    # print("liste stop",list_stop)

    max = 0
    for i in range (len(list_entre)):
        if list_entre[i] > max :
            indice_du_prix_entre_le_plus_haut = i

    bougie_entre = liste_res[indice_du_prix_entre_le_plus_haut]
    #print("indice bougie entré, ", bougie_entre)
    #print("prix_achat", round(list_entre[indice_du_prix_entre_le_plus_haut],2))
    prix_achat = round(list_entre[indice_du_prix_entre_le_plus_haut],2)
       
    
    print("order id")
    
    
    if order_id != "":
        order_status = client.get_order(symbol="SOLUSDC", orderId=order_id)   #print("Statut de l'ordre :", order_status['status'])
        print("test si executer ou pas ",order_status.get("status"))
        if order_status.get("status") == "FILLED":
            max = 0
            for i in range (liste_res[indice_du_prix_entre_le_plus_haut], len(df)):
                if (df["high"][i] > max):
                    max = df["high"][i]
                    
            print("max, stop, paire, quantite", max, list_stop[indice_du_prix_entre_le_plus_haut], pair, quantite_actif)
            ordre_sell(list_stop[indice_du_prix_entre_le_plus_haut], quantite_actif,pair)
            order_id = ""
            #order_oco (max, list_stop[indice_du_prix_entre_le_plus_haut], pair, quantite_actif) 
    

    
    
    #faire un ordre du prix d'entre le plus bas
    if  client.get_open_orders(symbol=pair) == []  :
        _, order_id, quantite_actif = ordre_limite("SOLUSDC",900, prix_achat)
        list_faire_value_gap_deja_vsisite.add(liste_res[indice_du_prix_entre_le_plus_haut])
        del liste_res[indice_du_prix_entre_le_plus_haut]
        del les_date[indice_du_prix_entre_le_plus_haut]
        del list_entre[indice_du_prix_entre_le_plus_haut]
        del list_stop[indice_du_prix_entre_le_plus_haut]
    

    print(les_date)
    print("\n")
    time.sleep(20)  # pause de 10 secondes pour respirer un peu

    
        




    



# -*- coding: utf-8 -*-
def alter_currency_precision(env):
    """
    Post-init hook: actualiza res_currency por SQL
    para que USD tenga solo 2 decimales y rounding = 0.01.
    """
    cr = env.cr
    currency_code = 'USD'
    cr.execute(
        """
        UPDATE res_currency
        SET decimal_places = 2,
            rounding = 0.01
        WHERE name = %s
        """,
        (currency_code,),
    )
